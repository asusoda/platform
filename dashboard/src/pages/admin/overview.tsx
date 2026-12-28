// The superadmin home: the orgs in numbers, the server, the orgs that need something, and the latest changes.
import { useQuery } from '@tanstack/react-query';
import { Bot, Building2, CircleCheck, Cpu, Gauge, HardDrive, ListTodo, MemoryStick, Users, UserX } from 'lucide-react';
import { Link } from 'react-router';
import { ActivityList } from '../../components/activity-list';
import { OrgMark } from '../../components/org-mark';
import {
  Badge,
  Card,
  CardError,
  CardHeader,
  EmptyState,
  ErrorNote,
  ListBody,
  PageHeader,
  quietLink,
  Row,
  SkeletonRows,
  Stat,
  StatGrid,
} from '../../components/ui';
import { api } from '../../lib/api';
import type { AuditBody } from '../../lib/audit-log';
import { bytes } from '../../lib/format';
import type { ServerHealth, SuperadminOrg } from '../../lib/types';
import { BotBadge, Fact, loadText, memoryUsed, percentText, queueText, useServerHealth } from './server/health';
import { useAdminOrgs } from './use-orgs';

const RECENT_ROWS = 8;

export function OverviewPage() {
  const { data: orgs, error, isLoading } = useAdminOrgs();
  return (
    <>
      <PageHeader />
      {error ? (
        <div className="mb-6">
          <ErrorNote error={error} />
        </div>
      ) : null}
      <OrgStats orgs={orgs} />
      <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ServerSummary />
        {isLoading ? (
          <Card>
            <SkeletonRows rows={4} />
          </Card>
        ) : (
          <NeedsALook orgs={orgs ?? []} />
        )}
      </div>
      <RecentActivity />
    </>
  );
}

// orgs is undefined until the list is here. Each number shows "-" until then.
function OrgStats({ orgs }: { orgs: SuperadminOrg[] | undefined }) {
  const active = orgs?.filter((org) => org.is_active);
  const members = orgs?.reduce((sum, org) => sum + org.members, 0);
  return (
    <StatGrid className="mb-6">
      <Stat
        label="Organizations"
        value={orgs?.length ?? '-'}
        sub={active ? `${active.length} active` : undefined}
        icon={<Building2 className="size-4" />}
      />
      <Stat label="Members" value={members?.toLocaleString() ?? '-'} icon={<Users className="size-4" />} />
      <Stat label="No officer role" value={active?.filter((org) => !org.officer_role_id).length ?? '-'} icon={<UserX className="size-4" />} />
      <Stat label="Near a limit" value={orgs?.filter((org) => org.near.length).length ?? '-'} icon={<Gauge className="size-4" />} />
    </StatGrid>
  );
}

function ServerSummary() {
  const { data: health, error, isLoading } = useServerHealth();
  return (
    <Card>
      <CardHeader
        title="Server"
        action={
          <Link to="/admin/server" className={quietLink}>
            Details
          </Link>
        }
      />
      {error ? <CardError error={error} /> : null}
      {isLoading ? <SkeletonRows rows={4} /> : null}
      {health ? <ServerFacts health={health} /> : null}
    </Card>
  );
}

function ServerFacts({ health }: { health: ServerHealth }) {
  const { cpus, memory, disk } = health;
  return (
    <dl className="space-y-3 p-4 text-sm">
      <Fact label="Load" icon={Cpu}>
        {loadText(health)}
        {cpus ? ` on ${cpus} CPUs` : ''}
      </Fact>
      <Fact label="Memory" icon={MemoryStick}>
        {percentText(memoryUsed(health), memory?.total)}
        {memory ? ` of ${bytes(memory.total)}` : ''}
      </Fact>
      <Fact label="Disk" icon={HardDrive}>
        {percentText(disk?.used, disk?.total)}
        {disk ? ` of ${bytes(disk.total)}` : ''}
      </Fact>
      <Fact label="Discord bot" icon={Bot}>
        <BotBadge isReady={health.bot_ready} />
      </Fact>
      <Fact label="Jobs" icon={ListTodo}>
        {queueText(health)}
      </Fact>
    </dl>
  );
}

function NeedsALook({ orgs }: { orgs: SuperadminOrg[] }) {
  const flagged = orgs.map((org) => ({ org, issues: findIssues(org) })).filter(({ issues }) => issues.length);
  return (
    <Card>
      <CardHeader
        title="Needs a look"
        action={
          <Link to="/admin/orgs" className={quietLink}>
            Organizations
          </Link>
        }
      />
      <ListBody isEmpty={!flagged.length} empty={<EmptyState icon={CircleCheck} title="Nothing needs a look" />}>
        {flagged.map(({ org, issues }) => (
          <Row key={org.id}>
            <OrgMark name={org.name} logoUrl={org.icon_url} className="size-6" />
            <span className="min-w-0 flex-1 truncate text-sm font-medium">{org.name}</span>
            <span className="flex flex-wrap justify-end gap-1.5">
              {issues.map((issue) => (
                <Badge key={issue} tone="warn">
                  {issue}
                </Badge>
              ))}
            </span>
          </Row>
        ))}
      </ListBody>
    </Card>
  );
}

// What an org needs from the superadmin: an officer role, room under a limit, a look at its errors.
function findIssues(org: SuperadminOrg): string[] {
  const issues: string[] = [];
  if (org.is_active && !org.officer_role_id) issues.push('No officer role');
  if (org.near.length) issues.push(org.near.length === 1 ? 'Near a limit' : `Near ${org.near.length} limits`);
  if (org.open_errors) issues.push(org.open_errors === 1 ? '1 open error' : `${org.open_errors} open errors`);
  return issues;
}

function RecentActivity() {
  const log = useQuery({
    queryKey: ['superadmin-audit-recent'],
    queryFn: () => api<AuditBody>(`/api/superadmin/audit?limit=${RECENT_ROWS}`).then((body) => body.entries),
  });
  return (
    <Card>
      <CardHeader
        title="Recent activity"
        action={
          <Link to="/admin/audit" className={quietLink}>
            Audit log
          </Link>
        }
      />
      <ListBody error={log.error} loading={log.isLoading}>
        <ActivityList entries={log.data ?? []} empty="Nothing recorded yet." showOrg />
      </ListBody>
    </Card>
  );
}
