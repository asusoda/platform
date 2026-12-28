// The first page of an org: open problems, the main counts, the trends, and a short list from each module.
import { AlertTriangle } from 'lucide-react';
import { Link } from 'react-router';
import { ActivityList } from '../../components/activity-list';
import { moduleLabel } from '../../lib/modules';
import { BannerLink, Card, CardHeader, PageError, PageHeader, PageSkeleton, quietLink } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import { useCurrentOrg } from '../../lib/org';
import { useCi, useNotifications, useOverview } from '../../lib/queries';
import type { Notification } from '../../lib/types';
import { CiCard, FeedsCard, ServicesCard, SessionsCard } from './cards';
import { isModuleOn, OverviewStats } from './stats';
import { TrendsCard } from './trends';

export function OverviewPage() {
  const { prefix } = useCurrentOrg();
  const { data: overview, isLoading, error, refetch } = useOverview(prefix);
  // Asked for here and not in the cards, so all three requests start together
  const ci = useCi(prefix);
  const notifications = useNotifications(prefix);
  if (isLoading) return <PageSkeleton stats />;
  if (error || !overview) {
    return (
      <>
        <PageHeader />
        <PageError error={error ?? 'No data'} retry={() => void refetch()} />
      </>
    );
  }
  const { apps, feeds, godfather } = overview.sections;
  return (
    <>
      <PageHeader description={`Updated ${timeAgo(overview.generated_at)}.`} />
      <ProblemsBanner prefix={prefix} notifications={notifications.data?.notifications ?? []} />
      <OverviewStats overview={overview} />
      <TrendsCard prefix={prefix} />

      <div className="mt-6 grid gap-6 md:grid-cols-2 xl:grid-cols-[repeat(auto-fit,minmax(15rem,1fr))]">
        <CiCard repos={ci.data?.repos ?? []} />
        {isModuleOn(overview, 'hosting') ? <ServicesCard apps={apps.apps} /> : null}
        {isModuleOn(overview, 'feeds') ? <FeedsCard feeds={feeds.feeds} /> : null}
        {isModuleOn(overview, 'godfather') ? <SessionsCard sessions={godfather.sessions} /> : null}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Recent changes"
            action={
              <Link to="activity" className={quietLink}>
                Audit log
              </Link>
            }
          />
          <ActivityList entries={overview.activity.slice(0, 8)} empty="No changes recorded yet." />
        </Card>
        <Card>
          <CardHeader title="Jobs" />
          <ActivityList entries={overview.jobs.slice(0, 8)} empty="No job runs recorded for this organization." />
        </Card>
      </div>
    </>
  );
}

function ProblemsBanner({ prefix, notifications }: { prefix: string; notifications: Notification[] }) {
  const open = notifications.filter((notification) => !notification.resolved_at);
  if (!open.length) return null;
  const modules = new Set(open.map((notification) => moduleLabel(notification.module)));
  return (
    <BannerLink to={`/${prefix}/activity`} icon={AlertTriangle} tone="bad" label="Activity">
      <span className="font-medium">
        {open.length} {open.length === 1 ? 'problem needs' : 'problems need'} attention
      </span>
      <span className="ml-2 hidden text-muted sm:inline">{[...modules].join(', ')}</span>
    </BannerLink>
  );
}
