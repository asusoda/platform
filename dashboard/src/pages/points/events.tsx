// The events that points were given for, and the button that takes the points of an event back.
import { CalendarCheck } from 'lucide-react';
import { useMemo } from 'react';
import {
  Card,
  CardHeader,
  cx,
  DeleteButton,
  EmptyState,
  ErrorNote,
  ListBody,
  ShowMore,
  Table,
  Td,
  Th,
  Tr,
  useShowMore,
} from '../../components/ui';
import { compact, timeAgo } from '../../lib/format';
import type { PointsMember } from '../../lib/types';
import { entryCount, type EventGroup } from './entries';
import { useDeleteEventEntries } from './queries';

export function EventsTab({
  prefix,
  groups,
  members,
  loading,
  error,
}: {
  prefix: string;
  groups: EventGroup[];
  members: PointsMember[];
  loading: boolean;
  error: unknown;
}) {
  const page = useShowMore(groups, null);
  const emailById = useMemo(() => new Map(members.map((member) => [member.id, member.email])), [members]);
  const remove = useDeleteEventEntries(prefix);
  return (
    <Card>
      <CardHeader title="Events" />
      {remove.error ? (
        <div className="border-b border-line p-4">
          <ErrorNote error={remove.error} />
        </div>
      ) : null}
      <ListBody
        error={error}
        loading={loading}
        rows={5}
        isEmpty={!groups.length}
        empty={
          <EmptyState icon={CalendarCheck} title="No events yet">
            Award points with an event name, or upload event check-ins.
          </EmptyState>
        }
      >
        <Table>
          <thead>
            <tr>
              <Th>Event</Th>
              <Th className="hidden text-right sm:table-cell">Entries</Th>
              <Th className="text-right">Points</Th>
              <Th className="hidden text-right sm:table-cell">Last entry</Th>
              <Th>
                <span className="sr-only">Actions</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {page.shown.map((group) => {
              // The entry of somebody who is not a member anymore has no email, and cannot be deleted
              const emails = group.entries.flatMap((entry) => emailById.get(entry.user_id) || []);
              return (
                <EventRow
                  key={group.event}
                  group={group}
                  deletableCount={emails.length}
                  isDeleting={remove.isPending}
                  onDelete={() => remove.mutate({ event: group.event, emails })}
                />
              );
            })}
          </tbody>
        </Table>
        <ShowMore list={page} noun="events" />
      </ListBody>
    </Card>
  );
}

function EventRow({
  group,
  deletableCount,
  isDeleting,
  onDelete,
}: {
  group: EventGroup;
  deletableCount: number;
  isDeleting: boolean;
  onDelete: () => void;
}) {
  return (
    <Tr>
      <Td className="w-full max-w-0">
        <div className="truncate font-medium">{group.event}</div>
        <div className="truncate text-xs text-muted sm:hidden">
          {entryCount(group.entries.length)}, {timeAgo(group.last)}
        </div>
      </Td>
      <Td className="hidden text-right text-muted tabular-nums sm:table-cell">{group.entries.length}</Td>
      <Td className={cx('text-right tabular-nums', group.total < 0 && 'text-bad')}>{compact(group.total)}</Td>
      <Td className="hidden text-right text-xs whitespace-nowrap text-muted sm:table-cell">{timeAgo(group.last)}</Td>
      <Td className="pr-2 pl-0">
        <DeleteButton
          title="Delete the entries of this event"
          label={`Delete the entries of ${group.event}`}
          question={deleteQuestion(group, deletableCount)}
          onDelete={onDelete}
          disabled={!deletableCount || isDeleting}
        />
      </Td>
    </Tr>
  );
}

function deleteQuestion(group: EventGroup, deletableCount: number): string {
  const keptCount = group.entries.length - deletableCount;
  const effect = group.total < 0 ? 'Members get these points back.' : 'Members lose these points.';
  const kept = keptCount ? ` ${entryCount(keptCount)} of people who are not members stay.` : '';
  return `Delete ${entryCount(deletableCount)} of ${group.event}? ${effect}${kept}`;
}
