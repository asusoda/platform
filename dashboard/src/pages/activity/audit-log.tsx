// The audit log of the org, newest first, one page of entries at a time.
import { queryOptions } from '@tanstack/react-query';
import { ActivityList } from '../../components/activity-list';
import { Card, ErrorAbove, ListBody, LoadMore } from '../../components/ui';
import { api } from '../../lib/api';
import { type AuditBody, useAuditLog } from '../../lib/audit-log';
import { useCurrentOrg } from '../../lib/org';

// The timeline reads this many entries. This tab pages through the rest.
const TIMELINE_ROWS = 100;

const auditPath = (orgId: number | undefined) => `/api/organizations/${orgId}/audit`;

export const recentAuditQuery = (orgId: number | undefined) =>
  queryOptions({
    queryKey: ['audit', orgId, 'timeline'],
    queryFn: () => api<AuditBody>(`${auditPath(orgId)}?limit=${TIMELINE_ROWS}`),
    enabled: orgId !== undefined,
  });

export function AuditLog() {
  const { org } = useCurrentOrg();
  const log = useAuditLog({ queryKey: ['audit', org?.id], path: auditPath(org?.id), isReady: org !== undefined });
  const entries = log.data?.pages.flatMap((page) => page.entries) ?? [];
  return (
    <>
      <ErrorAbove error={log.error} />
      <Card>
        <ListBody loading={log.isLoading || !org} rows={8}>
          <ActivityList entries={entries} empty="Nothing recorded yet." />
        </ListBody>
      </Card>
      <LoadMore list={log} className="mt-6" />
    </>
  );
}
