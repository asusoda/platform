// The org's errors from the Platform error log, with resolve, reopen and delete for the selected rows.
import { Bug } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { ErrorList } from '../../components/error-list';
import { SelectionBar, useSelection } from '../../components/selection';
import { Card, EmptyState, ErrorNote, ListBody, Select } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { type ErrorAction, type ErrorStatus, useErrorChange, useErrors } from '../../lib/queries';
import { DeleteSelectedButton, ResolveButton } from './selection-actions';

export function ErrorsTab() {
  const { prefix } = useCurrentOrg();
  const [status, setStatus] = useState<ErrorStatus>('open');
  const list = useErrors(prefix, status);
  const change = useErrorChange(prefix);
  const errors = list.data?.errors ?? [];
  const selection = useSelection(errors.map((error) => error.id));
  const run = (action: ErrorAction, ids: number[]) => change.mutate({ action, ids }, { onSuccess: selection.clear });
  const isOpen = status === 'open';

  return (
    <div className="grid gap-4">
      {list.error ? <ErrorNote error={list.error} /> : null}
      {change.error ? <ErrorNote error={change.error} /> : null}
      <Card data-selecting={selection.count > 0}>
        <SelectionBar
          selection={selection}
          total={errors.length}
          noun={isOpen ? 'open errors' : 'resolved errors'}
          extra={
            <Select value={status} onChange={(event) => setStatus(event.target.value as ErrorStatus)} aria-label="Status" className="h-8 w-32! text-xs">
              <option value="open">Open</option>
              <option value="resolved">Resolved</option>
            </Select>
          }
        >
          <ResolveButton isOpen={isOpen} disabled={change.isPending} onChange={(action) => run(action, selection.ids)} />
          <DeleteSelectedButton
            question={`Delete ${selection.count} ${selection.count === 1 ? 'error' : 'errors'}? An error that happens again starts a new row.`}
            disabled={change.isPending}
            onDelete={() => run('delete', selection.ids)}
          />
        </SelectionBar>
        <ListBody loading={list.isLoading} rows={5} isEmpty={!errors.length} empty={<NoErrors isOpen={isOpen} />}>
          <ErrorList errors={errors} onChange={run} isBusy={change.isPending} selection={selection} />
        </ListBody>
      </Card>
      <p className="text-xs text-muted">
        {list.data?.webhook_set ? 'An alert destination gets new errors.' : 'No alert destination gets new errors.'}{' '}
        <Link to={`/${prefix}/alerts`} className="text-fg underline-offset-2 hover:underline">
          Alerts
        </Link>
      </p>
    </div>
  );
}

function NoErrors({ isOpen }: { isOpen: boolean }) {
  return (
    <EmptyState icon={Bug} title={isOpen ? 'No open errors' : 'Nothing resolved'}>
      {isOpen ? 'Errors of the API, bot, jobs, MCP server and dashboard show here.' : 'Resolved errors stay here for 90 days.'}
    </EmptyState>
  );
}
