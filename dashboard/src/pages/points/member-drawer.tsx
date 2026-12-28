// One member on the Points page: the live total, the points of the last 30 days and the entries by event.
import { Pencil, Plus } from 'lucide-react';
import { type ReactNode, useMemo } from 'react';
import { Badge, Button, cx, DeleteButton, Drawer, ErrorNote, SkeletonRows } from '../../components/ui';
import { compact, timeAgo } from '../../lib/format';
import type { PointsHistory, PointsMember } from '../../lib/types';
import { type EntryGroup, entryCount, givenIn30Days, groupEntries, type HistoryEntry, signed } from './entries';
import { memberKey, useDeleteEntry, useMemberHistory } from './queries';

export function MemberDrawer({
  prefix,
  member,
  onClose,
  onEdit,
  onAward,
}: {
  prefix: string;
  member: PointsMember | null;
  onClose: () => void;
  onEdit: (member: PointsMember) => void;
  onAward: (member: PointsMember) => void;
}) {
  const history = useMemberHistory(prefix, member ? memberKey(member) : '');
  return (
    <Drawer
      open={Boolean(member)}
      onClose={onClose}
      title={member?.name ?? member?.email ?? 'Member'}
      description={member?.email ?? member?.username ?? undefined}
    >
      {member ? (
        <div className="space-y-6">
          <MemberFacts member={member} />
          <MemberTotals member={member} history={history.data} />
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={() => onAward(member)}>
              <Plus className="size-4" /> Award points
            </Button>
            <Button onClick={() => onEdit(member)}>
              <Pencil className="size-4" /> Edit details
            </Button>
          </div>
          <PointsByEvent prefix={prefix} history={history.data} error={history.error} isLoading={history.isLoading} />
        </div>
      ) : null}
    </Drawer>
  );
}

function MemberFacts({ member }: { member: PointsMember }) {
  const facts = [member.major, member.academic_standing, member.asu_id ? `Student ID ${member.asu_id}` : null];
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Badge tone={member.discord_linked ? 'ok' : 'muted'}>{member.discord_linked ? 'Discord linked' : 'Discord not linked'}</Badge>
      {facts.filter(Boolean).map((fact) => (
        <span key={fact} className="text-xs text-muted">
          {fact}
        </span>
      ))}
    </div>
  );
}

// The total comes from the member list, so an award or a refetch of the list changes it at once.
function MemberTotals({ member, history }: { member: PointsMember; history?: PointsHistory }) {
  const given = useMemo(() => givenIn30Days(history?.points_history ?? []).total, [history]);
  return (
    <dl className="grid grid-cols-2 gap-3">
      <div className="rounded-lg border border-line p-3">
        <dt className="text-xs text-muted">Total</dt>
        <dd className={cx('mt-1 text-2xl font-semibold tabular-nums', member.points < 0 && 'text-bad')} aria-label="Total points">
          {compact(member.points)}
        </dd>
      </div>
      <div className="rounded-lg border border-line p-3">
        <dt className="text-xs text-muted">Last 30 days</dt>
        <dd className="mt-1 text-2xl font-semibold tabular-nums">{history ? `+${compact(given)}` : '-'}</dd>
      </div>
    </dl>
  );
}

function PointsByEvent({
  prefix,
  history,
  error,
  isLoading,
}: {
  prefix: string;
  history?: PointsHistory;
  error: unknown;
  isLoading: boolean;
}) {
  const remove = useDeleteEntry(prefix);
  const groups = useMemo(() => groupEntries(history?.points_history ?? []), [history]);
  return (
    <section aria-label="Points by event">
      <h3 className="mb-2 text-sm font-medium">
        By event{history ? <span className="ml-1.5 font-normal text-muted">{entryCount(history.points_history.length)}</span> : null}
      </h3>
      {error ? <ErrorNote error={error} /> : null}
      {remove.error ? (
        <div className="mb-3">
          <ErrorNote error={remove.error} />
        </div>
      ) : null}
      {isLoading ? <SkeletonRows rows={4} /> : null}
      {!isLoading && groups.length ? (
        <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line">
          {groups.map((group) => (
            <EventGroupRow key={group.key} group={group} isDeleting={remove.isPending} onDelete={remove.mutate} />
          ))}
        </ul>
      ) : null}
      {!isLoading && !groups.length ? <p className="text-sm text-muted">No points yet.</p> : null}
    </section>
  );
}

// One event or store order: its total, then each entry.
function EventGroupRow({ group, isDeleting, onDelete }: { group: EntryGroup; isDeleting: boolean; onDelete: (id: number) => void }) {
  const isOrder = group.order !== null;
  return (
    <li className="px-3 py-2.5">
      <div className="flex items-baseline gap-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{group.label}</span>
        {/* An order holds its points until a cancel or a delete gives them back */}
        {isOrder ? <span className="text-xs text-muted">{group.total < 0 ? 'held' : 'refunded'}</span> : null}
        <span className={cx('text-sm font-medium tabular-nums', group.total < 0 && 'text-bad')}>{signed(group.total)}</span>
      </div>
      <ul className="mt-1 space-y-0.5">
        {group.entries.map((entry) => (
          <EntryLine
            key={entry.id}
            entry={entry}
            source={isOrder ? orderStep(entry) : (entry.awarded_by_officer ?? 'Unknown')}
            showPoints={group.entries.length > 1}
          >
            {/* Store entries are the order's hold and refund, which the Store page changes, so they have no delete */}
            {isOrder ? (
              <span className="w-8 shrink-0" aria-hidden />
            ) : (
              <DeleteEntryButton entry={entry} isDeleting={isDeleting} onDelete={() => onDelete(entry.id)} />
            )}
          </EntryLine>
        ))}
      </ul>
    </li>
  );
}

const orderStep = (entry: HistoryEntry) => (entry.points < 0 ? 'Purchase' : 'Refund');

function EntryLine({
  entry,
  source,
  showPoints,
  children,
}: {
  entry: HistoryEntry;
  source: string;
  showPoints: boolean;
  children: ReactNode;
}) {
  return (
    <li className="flex items-center gap-2 text-xs text-muted">
      <span className="min-w-0 flex-1 truncate">
        {source}, {timeAgo(entry.timestamp)}
      </span>
      {showPoints ? <span className="tabular-nums">{signed(entry.points)}</span> : null}
      {children}
    </li>
  );
}

function DeleteEntryButton({ entry, isDeleting, onDelete }: { entry: HistoryEntry; isDeleting: boolean; onDelete: () => void }) {
  return (
    <DeleteButton
      title="Delete entry"
      label={entry.event ? `Delete the entry for ${entry.event}` : 'Delete the entry with no event'}
      question={entry.event ? `Delete ${signed(entry.points)} points for ${entry.event}?` : `Delete ${signed(entry.points)} points?`}
      onDelete={onDelete}
      disabled={isDeleting}
    />
  );
}
