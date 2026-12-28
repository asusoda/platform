// Open errors of every org and of the server, such as failed jobs. Only the superadmin sees them.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bug } from 'lucide-react';
import { useState } from 'react';
import { ErrorList } from '../../components/error-list';
import { Card, EmptyState, ListBody, PageHeader } from '../../components/ui';
import { api, send } from '../../lib/api';
import type { ErrorGroup } from '../../lib/types';
import { OrgFilter } from './org-filter';

// The filter for errors that belong to no org. An org prefix has no brackets, so the two cannot clash.
const SERVER = '(server)';
const ERROR_ROWS = 200;
const ERRORS_REFETCH_MS = 30_000;
const ERRORS_KEY = 'superadmin-errors';

export function ErrorsPage() {
  const [filter, setFilter] = useState('');
  const list = useOpenErrors(filter);
  const change = useErrorChange();
  const errors = list.data ?? [];
  return (
    <>
      <PageHeader
        action={
          <OrgFilter value={filter} onChange={setFilter}>
            <option value="">All</option>
            <option value={SERVER}>Server only</option>
          </OrgFilter>
        }
      />
      <Card>
        <ListBody
          error={list.error}
          loading={list.isLoading}
          isEmpty={!errors.length}
          empty={<EmptyState icon={Bug} title="No open errors" />}
        >
          <ErrorList
            errors={errors}
            showOrg={filter === ''}
            isBusy={change.isPending}
            onChange={(action, ids) => change.mutate({ action, ids })}
          />
        </ListBody>
      </Card>
    </>
  );
}

// The API has no filter for "no org", so the page reads every error and keeps the ones of the server.
function useOpenErrors(filter: string) {
  const isServerOnly = filter === SERVER;
  return useQuery({
    queryKey: [ERRORS_KEY, filter],
    queryFn: () => {
      const search = new URLSearchParams({ status: 'open', limit: String(ERROR_ROWS) });
      if (filter && !isServerOnly) search.set('org', filter);
      return api<{ errors: ErrorGroup[] }>(`/api/superadmin/errors?${search}`);
    },
    select: ({ errors }) => errors.filter((error) => !isServerOnly || error.org === null),
    refetchInterval: ERRORS_REFETCH_MS,
  });
}

function useErrorChange() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ action, ids }: { action: 'resolve' | 'reopen'; ids: number[] }) =>
      send(`/api/superadmin/errors/${action}`, 'POST', { ids }),
    onSuccess: () => client.invalidateQueries({ queryKey: [ERRORS_KEY] }),
  });
}
