// The LeetCode page: the settings of the daily question, and the last questions that the bot posted.
import { Badge, Card, CardHeader, ErrorNote, ListBody, PageHeader } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import type { LeetCodeSettings } from '../../lib/types';
import { useRecentPosts } from '../alerts/use-alerts';
import { DailyPosts } from './daily-posts';
import { LeetCodeForm } from './leetcode-form';
import { useLeetCodeSettings } from './use-leetcode';

export function LeetCodePage() {
  const { org, prefix } = useCurrentOrg();
  const posts = useRecentPosts(prefix, 'leetcode');
  const leetcode = useLeetCodeSettings(org?.id);
  const settings = leetcode.data?.settings;
  return (
    <>
      <PageHeader />
      <div className="space-y-6">
        <Card>
          <CardHeader title="Daily post" action={settings ? <ScheduleBadge settings={settings} /> : null} />
          <ListBody error={settings ? null : leetcode.error} loading={!settings} rows={3}>
            {settings && org ? <LeetCodeForm key={org.id} orgId={org.id} saved={settings} /> : null}
          </ListBody>
        </Card>
        {posts.error ? <ErrorNote error={posts.error} /> : null}
        {posts.data && !posts.error ? <DailyPosts posts={posts.data} /> : null}
      </div>
    </>
  );
}

function ScheduleBadge({ settings }: { settings: LeetCodeSettings }) {
  if (!settings.channel_id) return <Badge tone="muted">Off</Badge>;
  return <Badge tone="ok">{`Daily at ${settings.daily_time ?? '09:00'}`}</Badge>;
}
