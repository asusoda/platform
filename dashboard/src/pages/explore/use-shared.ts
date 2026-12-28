// The Shared requests: the sub-modules and apps that Platform runs once for every org, and the org's subscriptions.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { SharedApp, SharedAppSubscribe, Submodule } from '../../lib/types';

export const sharedContentKey = (prefix: string) => ['submodules', prefix];
const sharedAppsKey = (prefix: string) => ['shared-apps', prefix];

const submodulesPath = (prefix: string) => `/api/dashboard/${prefix}/submodules`;
const sharedAppsPath = (prefix: string) => `/api/dashboard/${prefix}/shared-apps`;
const appSubscriptionPath = (prefix: string, app: SharedApp) => `${sharedAppsPath(prefix)}/${app.name}/subscription`;

// The shared sub-modules an org can subscribe to, such as knowledge.asu or feeds.jobs.
export function useSharedContent(prefix: string) {
  return useQuery({
    queryKey: sharedContentKey(prefix),
    queryFn: () => api<{ submodules: Submodule[] }>(submodulesPath(prefix)),
  });
}

// Subscribe or end a subscription, which turns the sub-module's switch on or off. Refreshes the lists that read it:
// the module catalog, knowledge and feed presets.
export function useSubscription(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ name, isOn }: { name: string; isOn: boolean }) =>
      send(`${submodulesPath(prefix)}/${name}/subscription`, isOn ? 'PUT' : 'DELETE'),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: sharedContentKey(prefix) });
      client.invalidateQueries({ queryKey: ['catalog', prefix] });
      client.invalidateQueries({ queryKey: ['knowledge', prefix] });
      client.invalidateQueries({ queryKey: ['feeds', prefix] });
    },
  });
}

export function useSharedApps(prefix: string) {
  return useQuery({
    queryKey: sharedAppsKey(prefix),
    queryFn: () => api<{ apps: SharedApp[] }>(sharedAppsPath(prefix)),
  });
}

// Subscribes the org to an app and invites people to it. The answer has one result for each email.
export function useInviteToApp(prefix: string, app: SharedApp) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (emails: string[]) => send<SharedAppSubscribe>(appSubscriptionPath(prefix, app), 'PUT', { emails }),
    onSuccess: () => client.invalidateQueries({ queryKey: sharedAppsKey(prefix) }),
  });
}

export function useLeaveApp(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (app: SharedApp) => send(appSubscriptionPath(prefix, app), 'DELETE'),
    onSuccess: () => client.invalidateQueries({ queryKey: sharedAppsKey(prefix) }),
  });
}
