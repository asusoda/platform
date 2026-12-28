// What every part of the Godfather page uses: the API paths, the shared queries, and the labels of a pod.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, api, send } from '../../lib/api';
import type { Tone } from '../../lib/format';
import type { Pod } from '../../lib/types';

export const godfatherPath = (prefix: string) => `/api/compute/${prefix}`;
export const podPath = (prefix: string, podId: string) => `${godfatherPath(prefix)}/pods/${encodeURIComponent(podId)}`;
export const podsKey = (prefix: string) => ['godfather', prefix, 'pods'];

export function usePods(prefix: string) {
  return useQuery({
    queryKey: podsKey(prefix),
    queryFn: () => api<{ pods: Pod[] }>(`${godfatherPath(prefix)}/pods`).then((body) => body.pods),
    enabled: Boolean(prefix),
    refetchInterval: 15_000,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
  });
}

export type GodfatherSettings = { pod_image: string | null; deployment_pod_image: string };

export function useGodfatherSettings(prefix: string) {
  return useQuery({
    queryKey: ['godfather', prefix, 'settings'],
    queryFn: () => api<{ settings: GodfatherSettings }>(`${godfatherPath(prefix)}/settings`).then((body) => body.settings),
    enabled: Boolean(prefix),
  });
}

// Refetches the pod list and the overview after a change.
export function useRefreshGodfather(prefix: string) {
  const client = useQueryClient();
  return () => {
    client.invalidateQueries({ queryKey: ['godfather', prefix] });
    client.invalidateQueries({ queryKey: ['overview', prefix] });
  };
}

export type PodAction = 'start' | 'stop' | 'restart' | 'terminate' | 'recreate';

export function usePodAction(prefix: string, podId: string) {
  const refresh = useRefreshGodfather(prefix);
  return useMutation({
    mutationFn: (action: PodAction) => send(`${podPath(prefix, podId)}/action`, 'POST', { action }),
    onSuccess: refresh,
  });
}

// True when the pod list failed because the org has no key for a pod's provider.
export function isMissingKey(error: unknown): boolean {
  return error instanceof ApiError && error.status === 400 && error.message.includes('runpod_api_key');
}

export function statusTone(status: string | null): Tone {
  if (status === 'RUNNING') return 'ok';
  if (status === 'EXITED' || status === 'STOPPED') return 'muted';
  if (status === 'GONE' || status === 'TERMINATED' || status === 'FAILED') return 'bad';
  if (status === 'UNKNOWN' || !status) return 'warn';
  return 'active';
}

export function statusLabel(status: string | null): string {
  if (!status) return 'Unknown';
  if (status === 'EXITED') return 'Stopped';
  return status.charAt(0) + status.slice(1).toLowerCase();
}

// A short name for the hardware the provider placed the pod on.
export function machineLabel(machine: Record<string, unknown> | null): string | null {
  if (!machine) return null;
  const gpuType = machine.gpuType as Record<string, unknown> | undefined;
  const names = [
    gpuType?.displayName,
    machine.gpuDisplayName,
    machine.gpuTypeId,
    machine.cpuTypeId,
    machine.location,
    machine.dataCenterId,
  ];
  return names.find(isText) ?? null;
}

const isText = (value: unknown): value is string => typeof value === 'string' && value !== '';

export function costLabel(cost: number | string | null): string | null {
  const value = typeof cost === 'string' ? Number(cost) : cost;
  if (value === null || !Number.isFinite(value)) return null;
  const digits = value > 0 && value < 0.1 ? 3 : 2;
  return `$${value.toFixed(digits)}/hr`;
}

export const isDiscordId = (value: string) => /^\d{5,25}$/.test(value);
