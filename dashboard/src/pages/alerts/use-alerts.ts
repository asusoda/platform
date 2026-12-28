// The Alerts requests: the destinations of an org, the messages sent to them, and the changes an officer makes.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { AlertList, AlertTest, Delivery, DeliveryList, Destination } from '../../lib/types';

// What the API takes to save a destination. kind is only for a new one. No url keeps the saved URL.
export type DestinationRequest = { name: string; events: string[]; url?: string; kind?: string };

const alertsPath = (prefix: string) => `/api/dashboard/${prefix}/alerts`;
const destinationPath = (prefix: string, destination: Destination) => `${alertsPath(prefix)}/${destination.id}`;

export function useAlerts(prefix: string) {
  return useQuery({ queryKey: ['alerts', prefix], queryFn: () => api<AlertList>(alertsPath(prefix)) });
}

const RECENT_MESSAGES = 20;
const RECENT_POSTS = 10;

// The last messages of every source: events, feeds, tests and LeetCode posts.
export function useRecentMessages(prefix: string) {
  return useQuery({
    queryKey: ['alerts', prefix, 'deliveries'],
    queryFn: () => api<DeliveryList>(`${alertsPath(prefix)}/deliveries?limit=${RECENT_MESSAGES}`),
    enabled: Boolean(prefix),
  });
}

// The last messages of one source.
export function useRecentPosts(prefix: string, source: Delivery['source']) {
  return useQuery({
    queryKey: ['alerts', prefix, 'deliveries', source],
    queryFn: () => api<DeliveryList>(`${alertsPath(prefix)}/deliveries?source=${source}&limit=${RECENT_POSTS}`),
    select: (body) => body.deliveries.filter((delivery) => delivery.source === source),
  });
}

// Adds a destination when destination is null, else changes it.
export function useSaveDestination(prefix: string, destination: Destination | null, onDone: () => void) {
  const refresh = useRefreshAlerts(prefix);
  return useMutation({
    mutationFn: (request: DestinationRequest) =>
      destination ? send(destinationPath(prefix, destination), 'PUT', request) : send(alertsPath(prefix), 'POST', request),
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
}

// The switch and buttons of one destination.
export function useDestinationActions(prefix: string, destination: Destination) {
  const refresh = useRefreshAlerts(prefix);
  const path = destinationPath(prefix, destination);
  const toggle = useMutation({ mutationFn: () => send(path, 'PUT', { enabled: !destination.enabled }), onSuccess: refresh });
  const test = useMutation({ mutationFn: () => send<AlertTest>(`${path}/test`, 'POST'), onSuccess: refresh });
  const remove = useMutation({ mutationFn: () => send(path, 'DELETE'), onSuccess: refresh });
  return { toggle, test, remove, error: toggle.error ?? test.error ?? remove.error };
}

function useRefreshAlerts(prefix: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ['alerts', prefix] });
}
