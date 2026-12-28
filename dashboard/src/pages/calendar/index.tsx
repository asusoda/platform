// The Calendar page: the sync from a Notion database to a Google calendar, and the events that are next.
import { RefreshCw } from 'lucide-react';
import { IntegrationHint } from '../../components/integration-hint';
import { Button, Card, cx, ErrorAbove, ErrorNote, OkNote, PageHeader, SkeletonRows } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { SettingsCard } from './settings-card';
import { UpcomingEvents } from './upcoming-events';
import { useCalendarSettings, useSyncCalendar } from './use-calendar';

export function CalendarPage() {
  const { org, prefix } = useCurrentOrg();
  const settings = useCalendarSettings(org?.id);
  const sync = useSyncCalendar(prefix, org?.id);
  const saved = settings.data;
  return (
    <>
      <PageHeader
        action={
          <Button variant="primary" onClick={() => sync.mutate()} disabled={!saved?.notion_database_id || sync.isPending}>
            <RefreshCw className={cx('size-4', sync.isPending && 'animate-spin')} />
            {sync.isPending ? 'Syncing' : 'Sync now'}
          </Button>
        }
      />
      <IntegrationHint keys={['notion', 'google']} />
      <ErrorAbove error={sync.error} />
      {sync.data ? <OkNote className="mb-4">{sync.data.message ?? 'Sync done.'}</OkNote> : null}
      <div className="space-y-6">
        {saved && org ? (
          <>
            <SettingsCard orgId={org.id} prefix={prefix} saved={saved} />
            <UpcomingEvents prefix={prefix} databaseId={saved.notion_database_id} />
          </>
        ) : (
          <SettingsPlaceholder error={settings.error} />
        )}
      </div>
    </>
  );
}

// What shows in place of the settings while they load, or when they do not.
function SettingsPlaceholder({ error }: { error: unknown }) {
  if (error) return <ErrorNote error={error} />;
  return (
    <Card>
      <SkeletonRows rows={3} />
    </Card>
  );
}
