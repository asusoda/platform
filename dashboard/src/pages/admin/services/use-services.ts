// The containers and host processes of the server: read, start, stop, and who owns each.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../../lib/api';
import type { ServerService, ServerServices } from '../../../lib/types';

const SERVICES_PATH = '/api/superadmin/server/services';
const SERVICES_KEY = ['superadmin-services'];
const SERVICES_REFETCH_MS = 30_000;

export type ServiceAction = 'start' | 'stop' | 'restart';

const servicePath = (name: string) => `${SERVICES_PATH}/${encodeURIComponent(name)}`;
export const serviceLogsPath = (service: ServerService) => `${servicePath(service.name)}/logs`;

export function useServices() {
  return useQuery({ queryKey: SERVICES_KEY, queryFn: () => api<ServerServices>(SERVICES_PATH), refetchInterval: SERVICES_REFETCH_MS });
}

// The runner's policy decides which services allow an action.
export function useServiceAction(service: ServerService) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (action: ServiceAction) => send(`${servicePath(service.name)}/action`, 'POST', { action }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: SERVICES_KEY });
      client.invalidateQueries({ queryKey: ['logs', serviceLogsPath(service)] });
    },
  });
}

export function useSetOwner() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ name, value }: { name: string; value: string }) => send(servicePath(name), 'PUT', parseOwner(value)),
    onSuccess: () => client.invalidateQueries({ queryKey: SERVICES_KEY }),
  });
}

const ORG_VALUE = 'org:';

// The value of the Owner select: auto (from the container's labels), platform, infrastructure or org:<id>.
export const orgValue = (orgId: number | undefined) => `${ORG_VALUE}${orgId}`;

export function ownerValue(service: ServerService): string {
  if (!service.set) return 'auto';
  if (service.owner === 'org') return orgValue(service.org?.id);
  return service.owner ?? 'auto';
}

// The other way: what the API saves for a value of the select.
function parseOwner(value: string) {
  if (value === 'auto') return { owner: null, organization_id: null };
  if (value.startsWith(ORG_VALUE)) return { owner: 'org', organization_id: Number(value.slice(ORG_VALUE.length)) };
  return { owner: value, organization_id: null };
}
