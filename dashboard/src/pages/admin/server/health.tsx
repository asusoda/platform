// The health of the server, and the small parts that Overview and Server both show.
import { useQuery } from '@tanstack/react-query';
import type { ComponentType, ReactNode } from 'react';
import { Badge } from '../../../components/ui';
import { api } from '../../../lib/api';
import type { ServerHealth } from '../../../lib/types';

const HEALTH_REFETCH_MS = 30_000;

export function useServerHealth() {
  return useQuery({
    queryKey: ['superadmin-server'],
    queryFn: () => api<ServerHealth>('/api/superadmin/server'),
    refetchInterval: HEALTH_REFETCH_MS,
  });
}

// One line of a facts list: an icon and label on the left, the value on the right.
export function Fact({ label, icon: Icon, children }: { label: string; icon: ComponentType<{ className?: string }>; children: ReactNode }) {
  return (
    <div className="flex min-w-0 items-center justify-between gap-3">
      <dt className="flex shrink-0 items-center gap-2 text-muted">
        <Icon className="size-4" />
        {label}
      </dt>
      <dd className="min-w-0 truncate text-right tabular-nums">{children}</dd>
    </div>
  );
}

// Whether the Discord bot answers. null means the deployment has no bot.
export function BotBadge({ isReady }: { isReady: boolean | null }) {
  if (isReady === null) return <Badge>Not set up</Badge>;
  return <Badge tone={isReady ? 'ok' : 'bad'}>{isReady ? 'Answers' : 'Not available'}</Badge>;
}

// The host names the memory that is free. The page shows the memory in use.
export const memoryUsed = ({ memory }: ServerHealth) => (memory ? memory.total - memory.available : null);

export function percentText(part: number | null | undefined, total: number | null | undefined): string {
  if (part == null || !total) return '-';
  return `${Math.round((part / total) * 100)}%`;
}

export const loadText = ({ load }: ServerHealth) => (load ? load[0].toFixed(2) : '-');

// The jobs line: the count of each status in the queue.
export function queueText({ jobs }: ServerHealth): string {
  const counts = Object.entries(jobs.queue).map(([status, total]) => `${total} ${status}`);
  return counts.join(', ') || 'Queue empty';
}
