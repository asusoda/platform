// The changes to one integration: its keys, a test call, and the sign-in for agents.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { send } from '../../lib/api';
import type { Integration, IntegrationList, IntegrationTest } from '../../lib/types';

// The value of each field to save, by field name. null clears a saved value.
export type FieldValues = Record<string, string | null>;

const integrationPath = (prefix: string, integration: Integration) => `/api/dashboard/${prefix}/integrations/${integration.key}`;

export function useSaveIntegration(prefix: string, integration: Integration, onDone: () => void) {
  const setList = useSetIntegrations(prefix);
  return useMutation({
    mutationFn: (fields: FieldValues) => send<IntegrationList>(integrationPath(prefix, integration), 'PUT', { fields }),
    onSuccess: (list) => {
      setList(list);
      onDone();
    },
  });
}

export function useTestIntegration(prefix: string, integration: Integration) {
  return useMutation({ mutationFn: () => send<IntegrationTest>(`${integrationPath(prefix, integration)}/test`, 'POST') });
}

// Signs in at the service. The browser leaves the dashboard and comes back after the sign-in.
export function useAgentSignIn(prefix: string, integration: Integration) {
  return useMutation({
    mutationFn: () => send<{ url: string }>(`${integrationPath(prefix, integration)}/oauth`, 'POST'),
    onSuccess: ({ url }) => window.location.assign(url),
  });
}

export function useAgentSignOut(prefix: string, integration: Integration) {
  const setList = useSetIntegrations(prefix);
  return useMutation({
    mutationFn: () => send<IntegrationList>(`${integrationPath(prefix, integration)}/oauth`, 'DELETE'),
    onSuccess: setList,
  });
}

// The answer to a change is the new list, so no second request is needed.
function useSetIntegrations(prefix: string) {
  const client = useQueryClient();
  return (list: IntegrationList) => {
    client.setQueryData(['integrations', prefix], list);
  };
}
