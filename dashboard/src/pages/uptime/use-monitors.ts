// The Uptime requests: the monitors of an org, the apps they can check, and the changes an officer makes.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { UptimeMonitor, UptimeTarget } from '../../lib/types';

const MONITORS_REFETCH_MS = 30_000;

// What the API takes to save a monitor.
export type MonitorRequest = Pick<
  UptimeMonitor,
  'name' | 'target_kind' | 'target' | 'expected_status' | 'interval_minutes' | 'timeout_seconds'
>;

const uptimePath = (prefix: string) => `/api/uptime/${prefix}`;
const monitorPath = (prefix: string, monitor: UptimeMonitor) => `${uptimePath(prefix)}/monitors/${monitor.id}`;

export function useMonitors(prefix: string) {
  return useQuery({
    queryKey: ['uptime', prefix],
    queryFn: () => api<{ monitors: UptimeMonitor[] }>(`${uptimePath(prefix)}/monitors`),
    refetchInterval: MONITORS_REFETCH_MS,
  });
}

// The Hosting apps that a monitor can check.
export function useUptimeTargets(prefix: string) {
  return useQuery({
    queryKey: ['uptime', prefix, 'targets'],
    queryFn: () => api<{ apps: UptimeTarget[] }>(`${uptimePath(prefix)}/targets`),
  });
}

// Adds a monitor when monitor is null, else changes it.
export function useSaveMonitor(prefix: string, monitor: UptimeMonitor | null, onDone: () => void) {
  const refresh = useRefreshMonitors(prefix);
  return useMutation({
    mutationFn: (request: MonitorRequest) =>
      monitor ? send(monitorPath(prefix, monitor), 'PUT', request) : send(`${uptimePath(prefix)}/monitors`, 'POST', request),
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
}

// The switch and buttons of a monitor row.
export function useMonitorActions(prefix: string) {
  const refresh = useRefreshMonitors(prefix);
  const toggle = useMutation({
    mutationFn: (monitor: UptimeMonitor) => send(monitorPath(prefix, monitor), 'PUT', { enabled: !monitor.enabled }),
    onSuccess: refresh,
  });
  const check = useMutation({
    mutationFn: (monitor: UptimeMonitor) => send(`${monitorPath(prefix, monitor)}/check`, 'POST'),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (monitor: UptimeMonitor) => send(monitorPath(prefix, monitor), 'DELETE'),
    onSuccess: refresh,
  });
  return { toggle, check, remove, error: toggle.error ?? check.error ?? remove.error };
}

function useRefreshMonitors(prefix: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ['uptime', prefix] });
}
