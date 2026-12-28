// The short lists of the Overview: the newest CI runs, the apps, the feeds and the next Godfather sessions.
import { BellRing, Boxes, CalendarClock, GitBranch } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Card, CardHeader, Dot, EmptyState, Mono, quietLink, Row } from '../../components/ui';
import { deployTone, runTone, timeAgo } from '../../lib/format';
import type { CiRepo, Overview } from '../../lib/types';

type Sections = Overview['sections'];

export function CiCard({ repos }: { repos: CiRepo[] }) {
  // only the newest run of each repo. the question here is just "is it green right now?".
  const runs = repos.flatMap((repo) => repo.runs.slice(0, 1).map((run) => ({ repo: repo.repo, ...run })));
  return (
    <ListCard
      title="CI"
      link={{ to: 'activity?tab=ci', label: 'All runs' }}
      empty={
        <EmptyState icon={GitBranch}>
          Add repositories in{' '}
          <Link to="activity?tab=ci" className="text-fg underline underline-offset-2">
            CI runs
          </Link>
          .
        </EmptyState>
      }
    >
      {runs.map((run) => (
        <a
          key={run.repo}
          href={run.url ?? undefined}
          target="_blank"
          rel="noreferrer"
          className="block transition-colors hover:bg-panel-2/50"
        >
          <Row>
            <Dot tone={runTone(run.status, run.conclusion)} />
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm">{run.repo}</div>
              <div className="truncate text-xs text-muted">
                {run.workflow} · {run.branch}
              </div>
            </div>
            <span className="shrink-0 text-xs text-muted tabular-nums">{timeAgo(run.started_at)}</span>
          </Row>
        </a>
      ))}
    </ListCard>
  );
}

export function ServicesCard({ apps }: { apps: Sections['apps']['apps'] }) {
  return (
    <ListCard title="Services" link={{ to: 'hosting', label: 'Details' }} empty={<EmptyState icon={Boxes}>No apps registered.</EmptyState>}>
      {apps.map((app) => (
        <Row key={app.name}>
          <Dot tone={deployTone(app.status)} />
          <span className="flex-1 truncate text-sm">{app.name}</span>
          <Mono>{app.tag ?? 'not deployed'}</Mono>
        </Row>
      ))}
    </ListCard>
  );
}

export function FeedsCard({ feeds }: { feeds: Sections['feeds']['feeds'] }) {
  return (
    <ListCard title="Feeds" empty={<EmptyState icon={BellRing}>No feeds.</EmptyState>}>
      {feeds.map((feed) => (
        <Row key={feed.key}>
          <Dot tone={feedTone(feed)} />
          <span className="flex-1 truncate text-sm">{feed.key}</span>
          <span className="text-xs text-muted tabular-nums">{feed.posted_7_days} this week</span>
        </Row>
      ))}
    </ListCard>
  );
}

export function SessionsCard({ sessions }: { sessions: Sections['godfather']['sessions'] }) {
  return (
    <ListCard
      title="Upcoming sessions"
      link={{ to: 'godfather', label: 'Godfather' }}
      empty={<EmptyState icon={CalendarClock}>No sessions scheduled.</EmptyState>}
    >
      {sessions.slice(0, 5).map((session) => (
        <Row key={`${session.pod_id}-${session.start_at}`}>
          <span className="flex-1 truncate text-sm">{session.title ?? session.pod_id}</span>
          <span className="text-xs text-muted tabular-nums">{timeAgo(session.start_at)}</span>
        </Row>
      ))}
    </ListCard>
  );
}

function ListCard({
  title,
  link,
  empty,
  children,
}: {
  title: string;
  link?: { to: string; label: string };
  empty: ReactNode;
  children: ReactNode[];
}) {
  return (
    <Card>
      <CardHeader
        title={title}
        action={
          link ? (
            <Link to={link.to} className={quietLink}>
              {link.label}
            </Link>
          ) : undefined
        }
      />
      {children.length ? children : empty}
    </Card>
  );
}

function feedTone(feed: Sections['feeds']['feeds'][number]) {
  if (!feed.enabled) return 'muted';
  return feed.last_error ? 'bad' : 'ok';
}
