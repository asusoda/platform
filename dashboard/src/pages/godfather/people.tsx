// Who can connect to a pod, who is connected now and who connected recently.
import { useQuery } from '@tanstack/react-query';
import { History, RefreshCw, ShieldCheck, Wifi } from 'lucide-react';
import type { ReactNode } from 'react';
import {
  Badge,
  BusyIcon,
  Button,
  Dialog,
  Dot,
  EmptyState,
  ErrorNote,
  Mono,
  SkeletonRows,
  Spinner,
  Table,
  Td,
  Th,
  Tr,
} from '../../components/ui';
import { api } from '../../lib/api';
import { elapsed, timeAgo, when } from '../../lib/format';
import type { Pod, PodConnected, PodMembers } from '../../lib/types';
import { podPath } from './shared';

export function PodMembersDialog({ prefix, pod, onClose, onEditAccess }: { prefix: string; pod: Pod; onClose: () => void; onEditAccess: () => void }) {
  const { data, error, isLoading } = useQuery({
    queryKey: ['godfather', prefix, 'pod-members', pod.id],
    queryFn: () => api<PodMembers>(`${podPath(prefix, pod.id)}/members`),
  });
  return (
    <Dialog open onClose={onClose} title={`Members of ${pod.name}`} wide>
      <div className="space-y-4">
        <ConnectedNow prefix={prefix} pod={pod} />
        {isLoading ? <SkeletonRows rows={3} /> : null}
        {error ? <ErrorNote error={error} /> : null}
        {data && !error ? (
          <>
            <Access access={data.access} onEdit={onEditAccess} />
            <Recent connections={data.recent} />
          </>
        ) : null}
      </div>
    </Dialog>
  );
}

function ConnectedNow({ prefix, pod }: { prefix: string; pod: Pod }) {
  const isRunning = pod.status === 'RUNNING';
  const live = useQuery({
    queryKey: ['godfather', prefix, 'connected', pod.id],
    queryFn: () => api<PodConnected>(`${podPath(prefix, pod.id)}/members/connected`),
    enabled: isRunning,
    retry: false,
  });
  const checkAgain = (
    <Button variant="ghost" size="icon" title="Check again" aria-label="Check again" onClick={() => live.refetch()} disabled={live.isFetching || !isRunning}>
      <BusyIcon isBusy={live.isFetching} icon={RefreshCw} />
    </Button>
  );
  return (
    <Section icon={Wifi} title="Connected now" hint="Live SSH sessions on the pod" action={checkAgain}>
      <LiveSessions isRunning={isRunning} isLoading={live.isLoading} connected={live.error ? undefined : live.data} />
    </Section>
  );
}

// connected is missing when the pod did not answer. The pod can also answer that it cannot read its sessions.
function LiveSessions({ isRunning, isLoading, connected }: { isRunning: boolean; isLoading: boolean; connected?: PodConnected }) {
  if (!isRunning) return <UnknownSessions reason="The pod is not running." />;
  if (isLoading) {
    return (
      <div className="flex items-center gap-2 px-3 py-3 text-sm text-muted">
        <Spinner className="size-3.5" /> Checking the pod
      </div>
    );
  }
  if (!connected) return <UnknownSessions reason="The pod did not answer." />;
  if (connected.state === 'unknown') return <UnknownSessions reason={connected.reason ?? 'The sessions on the pod cannot be read.'} />;
  if (!connected.sessions.length) return <p className="px-3 py-3 text-sm text-muted">Nobody is connected.</p>;
  return (
    <ul className="divide-y divide-line">
      {connected.sessions.map((session, index) => (
        <li key={`${session.username}-${index}`} className="flex items-center justify-between gap-3 px-3 py-2">
          <div className="flex min-w-0 items-center gap-2">
            <Dot tone="ok" />
            <Person name={session.name ?? session.username} id={session.discord_id} sub={<Mono>{session.username}</Mono>} />
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {session.is_admin ? <Badge tone="active">Root</Badge> : null}
            <span className="text-xs text-muted tabular-nums">{elapsed(session.seconds)}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

function UnknownSessions({ reason }: { reason: string }) {
  return (
    <div className="flex items-start gap-2 px-3 py-3 text-sm">
      <Badge tone="warn">
        <Dot tone="warn" />
        Unknown
      </Badge>
      <span className="text-muted">{reason}</span>
    </div>
  );
}

function Access({ access, onEdit }: { access: PodMembers['access']; onEdit: () => void }) {
  const changeButton = (
    <Button variant="ghost" onClick={onEdit}>
      Change
    </Button>
  );
  return (
    <Section icon={ShieldCheck} title="Access" hint="Officers can always connect, as root" action={changeButton}>
      <AllowedPeople access={access} />
    </Section>
  );
}

function AllowedPeople({ access }: { access: PodMembers['access'] }) {
  if (access.is_public) {
    return (
      <p className="flex items-center gap-2 px-3 py-3 text-sm">
        <Badge tone="ok">All members</Badge>
        <span className="text-muted">Every member of the Discord server can connect while it runs.</span>
      </p>
    );
  }
  if (!access.allowed.length) return <p className="px-3 py-3 text-sm text-muted">Only officers can connect.</p>;
  return (
    <ul className="max-h-48 divide-y divide-line overflow-y-auto">
      {access.allowed.map((person) => (
        <li key={person.discord_id} className="px-3 py-2">
          <Person name={person.name} id={person.discord_id} sub={person.name ? <Mono>{person.discord_id}</Mono> : null} />
        </li>
      ))}
    </ul>
  );
}

function Recent({ connections }: { connections: PodMembers['recent'] }) {
  return (
    <Section icon={History} title="Recent connections" hint="Last 90 days">
      {connections.length ? (
        <div className="max-h-72 overflow-y-auto">
          <Table>
            <thead>
              <tr>
                <Th>Member</Th>
                <Th className="hidden sm:table-cell">Folder</Th>
                <Th className="text-right">When</Th>
              </tr>
            </thead>
            <tbody>
              {connections.map((connection, index) => (
                <Tr key={`${connection.discord_id}-${connection.created_at}-${index}`}>
                  <Td className="w-full max-w-0">
                    <div className="flex items-center gap-2">
                      <Person name={connection.name ?? connection.username} id={connection.discord_id} />
                      {connection.is_admin ? <Badge tone="active">Root</Badge> : null}
                    </div>
                  </Td>
                  <Td className="hidden whitespace-nowrap sm:table-cell">
                    <Mono>{connection.username}</Mono>
                  </Td>
                  <Td className="text-right text-xs whitespace-nowrap text-muted tabular-nums" title={connection.created_at ? when(connection.created_at) : undefined}>
                    {timeAgo(connection.created_at)}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </div>
      ) : (
        <EmptyState icon={History}>Nobody connected in the last 90 days.</EmptyState>
      )}
    </Section>
  );
}

function Person({ name, id, sub }: { name: string | null; id: string | null; sub?: ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="truncate text-sm font-medium">{name ?? (id ? <Mono>{id}</Mono> : 'Unknown member')}</div>
      {sub ? <div className="truncate text-xs text-muted">{sub}</div> : null}
    </div>
  );
}

function Section({ icon: Icon, title, hint, action, children }: { icon: typeof Wifi; title: string; hint?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-line">
      <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <Icon className="size-4 shrink-0 text-muted" />
          <div className="min-w-0">
            <h3 className="truncate text-sm font-medium">{title}</h3>
            {hint ? <p className="truncate text-xs text-muted">{hint}</p> : null}
          </div>
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
