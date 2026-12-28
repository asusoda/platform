// The audit log of every org and of the server, newest first, one page of entries at a time.
import { useState } from 'react';
import { ActivityList } from '../../components/activity-list';
import { Card, ListBody, LoadMore, PageHeader } from '../../components/ui';
import { useAuditLog } from '../../lib/audit-log';
import { OrgFilter } from './org-filter';

export function AuditPage() {
  const [org, setOrg] = useState('');
  const log = useAuditLog({ queryKey: ['superadmin-audit', org], path: '/api/superadmin/audit', params: org ? { org } : {} });
  const entries = log.data?.pages.flatMap((page) => page.entries) ?? [];
  return (
    <>
      <PageHeader
        action={
          <OrgFilter value={org} onChange={setOrg}>
            <option value="">All organizations</option>
          </OrgFilter>
        }
      />
      <Card>
        <ListBody error={log.error} loading={log.isLoading} rows={6}>
          <ActivityList entries={entries} empty="Nothing recorded yet." showOrg={!org} />
        </ListBody>
      </Card>
      <LoadMore list={log} className="mt-4" />
    </>
  );
}
