// The next sessions of every pod of the org.
import { CalendarClock } from 'lucide-react';
import { Card, CardHeader, EmptyState, ListBody, Mono, Table, Td, TextButton, Th, Tr } from '../../components/ui';
import { duration, timeAgo, when } from '../../lib/format';
import { useOverview } from '../../lib/queries';
import type { Overview, Pod } from '../../lib/types';
import type { PodDialog } from './pods';

type UpcomingSession = Overview['sections']['godfather']['sessions'][number];

export function UpcomingSessions({ prefix, pods, open }: { prefix: string; pods: Pod[]; open: (dialog: PodDialog) => void }) {
  const overview = useOverview(prefix);
  const sessions = [...(overview.data?.sections.godfather.sessions ?? [])].sort((first, second) => first.start_at.localeCompare(second.start_at));
  return (
    <Card>
      <CardHeader title="Upcoming sessions" hint={sessions.length ? `${sessions.length} sessions` : undefined} />
      <ListBody
        loading={overview.isLoading}
        rows={3}
        isEmpty={!sessions.length}
        empty={<EmptyState icon={CalendarClock}>No upcoming sessions.</EmptyState>}
      >
        <Table>
          <thead>
            <tr>
              <Th>Session</Th>
              <Th className="hidden sm:table-cell">Pod</Th>
              <Th className="text-right">Starts</Th>
              <Th className="hidden text-right sm:table-cell">Length</Th>
            </tr>
          </thead>
          <tbody>
            {sessions.map((session) => (
              <SessionRow
                key={`${session.pod_id}-${session.start_at}`}
                session={session}
                pod={pods.find((pod) => pod.id === session.pod_id)}
                open={open}
              />
            ))}
          </tbody>
        </Table>
      </ListBody>
    </Card>
  );
}

// The pod is missing when it was deleted and its session was not.
function SessionRow({ session, pod, open }: { session: UpcomingSession; pod?: Pod; open: (dialog: PodDialog) => void }) {
  return (
    <Tr>
      <Td className="w-full max-w-0">
        <div className="truncate font-medium">{session.title ?? 'Session'}</div>
        <div className="truncate text-xs text-muted sm:hidden">{pod?.name ?? session.pod_id}</div>
      </Td>
      <Td className="hidden whitespace-nowrap sm:table-cell">
        {pod ? (
          <TextButton tone="strong" className="font-normal" onClick={() => open({ kind: 'sessions', pod })}>
            {pod.name}
          </TextButton>
        ) : (
          <Mono>{session.pod_id}</Mono>
        )}
      </Td>
      <Td className="text-right text-xs whitespace-nowrap text-muted tabular-nums" title={when(session.start_at)}>
        {timeAgo(session.start_at)}
      </Td>
      <Td className="hidden text-right text-xs whitespace-nowrap text-muted tabular-nums sm:table-cell">
        {duration(session.start_at, session.stop_at)}
      </Td>
    </Tr>
  );
}
