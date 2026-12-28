// Problems that need an officer and events of the org, with resolve, reopen and delete for the selected rows.
import { CheckCheck } from 'lucide-react';
import { useMemo, useState } from 'react';
import { NotificationItem } from '../../components/notification-item';
import { SelectionBar, useSelection } from '../../components/selection';
import { Card, EmptyState, ErrorNote, ListBody, Select, ShowMore, useShowMore } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { type NotificationAction, useNotificationChange, useNotifications } from '../../lib/queries';
import { ModuleFilter } from './module-filter';
import { DeleteSelectedButton, ResolveButton } from './selection-actions';

type Status = 'open' | 'resolved';
const ROWS_AT_ONCE = 50;

export function NotificationsTab() {
  const { prefix } = useCurrentOrg();
  const { data, isLoading, error } = useNotifications(prefix);
  const change = useNotificationChange(prefix);
  const [status, setStatus] = useState<Status>('open');
  const [module, setModule] = useState('');
  const all = data?.notifications ?? [];
  const isOpen = status === 'open';
  const modules = useMemo(() => [...new Set(all.map((item) => item.module))], [all]);
  const matches = useMemo(
    () => all.filter((item) => Boolean(item.resolved_at) !== isOpen && (!module || item.module === module)),
    [all, isOpen, module],
  );
  const page = useShowMore(matches, `${status}:${module}`, ROWS_AT_ONCE);
  const selection = useSelection(page.shown.map((item) => item.id));
  const run = (action: NotificationAction, ids: string[]) => change.mutate({ action, ids }, { onSuccess: selection.clear });
  // A problem cannot be deleted: it goes away when its cause is fixed.
  const eventIds = new Set(all.filter((item) => item.kind === 'event').map((item) => item.id));
  const deletable = selection.ids.filter((id) => eventIds.has(id));
  const isPartial = deletable.length > 0 && deletable.length !== selection.count;

  return (
    <div className="grid gap-4">
      {error ? <ErrorNote error={error} /> : null}
      {change.error ? <ErrorNote error={change.error} /> : null}
      <Card data-selecting={selection.count > 0}>
        <SelectionBar
          selection={selection}
          total={matches.length}
          noun="notifications"
          extra={
            <>
              <ModuleFilter modules={modules} value={module} onChange={setModule} label="Feature" allLabel="All features" />
              <Select value={status} onChange={(event) => setStatus(event.target.value as Status)} aria-label="Status" className="h-8 w-32! text-xs">
                <option value="open">Open {data ? `(${data.open})` : ''}</option>
                <option value="resolved">Resolved</option>
              </Select>
            </>
          }
        >
          <ResolveButton isOpen={isOpen} disabled={change.isPending} onChange={(action) => run(action, selection.ids)} />
          <DeleteSelectedButton
            label={isPartial ? `Delete ${deletable.length}` : 'Delete'}
            question={`Delete ${deletable.length} ${deletable.length === 1 ? 'event' : 'events'}? This cannot be undone.`}
            title={deletable.length ? undefined : 'Only events can be deleted. Resolve a problem instead.'}
            disabled={change.isPending || !deletable.length}
            onDelete={() => run('delete', deletable)}
          />
        </SelectionBar>
        <ListBody loading={isLoading} rows={6} isEmpty={!page.shown.length} empty={<NoNotifications isOpen={isOpen} />}>
          <ul className="divide-y divide-line">
            {page.shown.map((item) => (
              <NotificationItem key={item.id} item={item} isSelected={selection.has(item.id)} onSelect={() => selection.toggle(item.id)} />
            ))}
          </ul>
          <ShowMore list={page} noun="notifications" />
        </ListBody>
      </Card>
    </div>
  );
}

function NoNotifications({ isOpen }: { isOpen: boolean }) {
  return (
    <EmptyState icon={CheckCheck} title={isOpen ? 'Nothing needs attention' : 'Nothing resolved'}>
      {isOpen ? 'New problems and events show here and on the bell.' : 'Resolved notifications show here.'}
    </EmptyState>
  );
}
