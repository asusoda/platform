// The cards of the member Godfather page: pods, next sessions, recent connections and the CLI commands.
import { CalendarClock, Cpu, History, Terminal } from 'lucide-react';
import type { ReactNode } from 'react';
import { Badge, Card, CardHeader, Code, EmptyState } from '../../components/ui';
import { timeAgo, when } from '../../lib/format';
import type { MemberConnection, MemberPod, MemberSession } from './use-member-godfather';

const STATUS_TONE: Record<string, 'ok' | 'warn' | 'muted'> = { RUNNING: 'ok', EXITED: 'muted', UNKNOWN: 'warn' };

export function PodsCard({ pods }: { pods: MemberPod[] }) {
  return (
    <ListCard
      title="Pods"
      isEmpty={!pods.length}
      empty={
        <EmptyState icon={Cpu} title="No pods yet">
          An officer gives you access to a pod.
        </EmptyState>
      }
    >
      {pods.map((pod) => (
        <li key={pod.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
          <span className="font-medium">{pod.name}</span>
          <span className="flex gap-1.5">
            {pod.image_current ? null : <Badge tone="warn">Old image</Badge>}
            <Badge tone={STATUS_TONE[pod.status] ?? 'muted'}>{pod.status.toLowerCase()}</Badge>
          </span>
        </li>
      ))}
    </ListCard>
  );
}

export function SessionsCard({ sessions }: { sessions: MemberSession[] }) {
  return (
    <ListCard title="Next sessions" isEmpty={!sessions.length} empty={<EmptyState icon={CalendarClock} title="No sessions scheduled" />}>
      {sessions.map((session) => (
        <li key={`${session.pod_id}-${session.start_at}`} className="flex flex-wrap justify-between gap-2 px-4 py-3 text-sm">
          <span>
            <span className="font-medium">{session.title}</span> <span className="text-muted">on {session.pod_name}</span>
          </span>
          <span className="text-muted tabular-nums">{when(session.start_at)}</span>
        </li>
      ))}
    </ListCard>
  );
}

export function ConnectionsCard({ connections }: { connections: MemberConnection[] }) {
  return (
    <ListCard title="Recent connections" isEmpty={!connections.length} empty={<EmptyState icon={History} title="No connections yet" />}>
      {connections.map((connection) => (
        <li key={`${connection.pod_id}-${connection.created_at}`} className="flex justify-between gap-2 px-4 py-3 text-sm">
          <span>
            {connection.pod_name ?? connection.pod_id} {connection.is_admin ? <Badge tone="warn">root</Badge> : null}
          </span>
          <span className="text-muted">{timeAgo(connection.created_at)}</span>
        </li>
      ))}
    </ListCard>
  );
}

export function ConnectCard({ prefix, install }: { prefix: string; install: string }) {
  const commands = [install, `godfather auth --org ${prefix}`, `godfather connect --org ${prefix}`];
  return (
    <Card>
      <CardHeader title="Connect" />
      <ol className="space-y-2 p-4 text-sm">
        {commands.map((command) => (
          <li key={command} className="flex items-center gap-2">
            <Terminal className="size-4 shrink-0 text-muted" /> <Code>{command}</Code>
          </li>
        ))}
      </ol>
    </Card>
  );
}

function ListCard({ title, isEmpty, empty, children }: { title: string; isEmpty: boolean; empty: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} />
      {isEmpty ? empty : <ul className="divide-y divide-line">{children}</ul>}
    </Card>
  );
}
