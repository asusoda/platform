// The Activity page: one timeline of everything, and a tab for the details of each source.
import type { ComponentType } from 'react';
import { TabBar, useTabParam } from '../../components/tabs';
import { PageHeader } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { useNotifications } from '../../lib/queries';
import { KnowledgeRuns } from '../knowledge/runs';
import { AuditLog } from './audit-log';
import { CiRuns } from './ci-runs';
import { ErrorsTab } from './errors';
import { NotificationsTab } from './notifications';
import { Timeline } from './timeline';

const TABS = [
  { id: 'timeline', label: 'Timeline' },
  { id: 'notifications', label: 'Notifications' },
  { id: 'errors', label: 'Errors' },
  { id: 'changes', label: 'Changes' },
  { id: 'knowledge', label: 'Knowledge runs' },
  { id: 'ci', label: 'CI runs' },
] as const;

const PANELS: Record<(typeof TABS)[number]['id'], ComponentType> = {
  timeline: Timeline,
  notifications: NotificationsTab,
  errors: ErrorsTab,
  changes: AuditLog,
  knowledge: KnowledgeRuns,
  ci: CiRuns,
};

export function ActivityPage() {
  const { prefix } = useCurrentOrg();
  const openCount = useNotifications(prefix).data?.open ?? 0;
  const [tab, setTab] = useTabParam(TABS);
  const Panel = PANELS[tab];
  const badge = openCount ? <span className="ml-1.5 text-xs text-muted tabular-nums">{openCount}</span> : null;
  return (
    <>
      <PageHeader />
      <TabBar label="Activity" tabs={TABS} value={tab} onChange={setTab} extra={(id) => (id === 'notifications' ? badge : null)} />
      <Panel />
    </>
  );
}
