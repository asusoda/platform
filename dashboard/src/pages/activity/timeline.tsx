// Events, errors, changes, runs, posts and CI runs of the org in one list, newest first, with the open problems above.
import { ArrowUpRight, History } from 'lucide-react';
import { type ReactNode, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { Badge, Card, cx, Dot, EmptyState, ErrorAbove, ListBody, Segmented, ShowMore, useShowMore } from '../../components/ui';
import { TIMELINE_KINDS, type TimelineKind, type TimelineRow } from '../../lib/activity';
import { timeAgo } from '../../lib/format';
import { moduleLabel } from '../../lib/modules';
import { useCurrentOrg } from '../../lib/org';
import type { Notification } from '../../lib/types';
import { ModuleFilter } from './module-filter';
import { useTimeline } from './use-timeline';

const KIND_OPTIONS = [{ value: 'all' as const, label: 'All' }, ...TIMELINE_KINDS];
const ROWS_AT_ONCE = 50;

export function Timeline() {
  const { prefix } = useCurrentOrg();
  const { rows, problems, isLoading, error } = useTimeline();
  const [kind, setKind] = useState<TimelineKind | 'all'>('all');
  const [module, setModule] = useState('');
  const modules = useMemo(() => [...new Set(rows.map((row) => row.module))].sort(), [rows]);
  const matches = useMemo(
    () => rows.filter((row) => (kind === 'all' || row.kind === kind) && (!module || row.module === module)),
    [rows, kind, module],
  );
  const page = useShowMore(matches, `${kind}:${module}`, ROWS_AT_ONCE);
  return (
    <>
      {problems.length ? <Problems problems={problems} prefix={prefix} /> : null}
      <ErrorAbove error={error} />
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
          <Segmented label="Kind" value={kind} onChange={setKind} options={KIND_OPTIONS} />
          <ModuleFilter modules={modules} value={module} onChange={setModule} label="Module" allLabel="All modules" className="ml-auto" />
        </div>
        <ListBody loading={isLoading} rows={8} isEmpty={!page.shown.length} empty={<EmptyState icon={History} title="Nothing here yet" />}>
          <ul>
            {page.shown.map((row) => (
              <TimelineItem key={row.id} row={row} prefix={prefix} />
            ))}
          </ul>
          <ShowMore list={page} noun="rows" />
        </ListBody>
      </Card>
    </>
  );
}

// The problems that are open now: states, not rows with a time, so they sit above the timeline.
function Problems({ problems, prefix }: { problems: Notification[]; prefix: string }) {
  return (
    <Card className="mb-4 border-bad/30">
      <ul className="divide-y divide-line">
        {problems.map((problem) => (
          <li key={problem.id} className="flex min-h-11 items-center gap-3 px-4 py-2 text-sm">
            <Dot tone="bad" />
            <Badge>{moduleLabel(problem.module)}</Badge>
            <span className="min-w-0 flex-1 truncate" title={problem.message}>
              {problem.subject}
              <span className="ml-2 text-muted">{problem.message}</span>
            </span>
            <OpenLink title={problem.subject} prefix={prefix} link={problem.link} />
          </li>
        ))}
      </ul>
    </Card>
  );
}

function TimelineItem({ row, prefix }: { row: TimelineRow; prefix: string }) {
  const isCode = row.kind === 'change' || row.kind === 'run';
  return (
    <li className="cv-row flex items-start gap-3 border-b border-line px-4 py-3 last:border-0">
      <span className="mt-1.5">
        <Dot tone={row.tone} />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 items-center gap-2">
          <Badge>{moduleLabel(row.module)}</Badge>
          <span className={cx('truncate text-sm', isCode && 'font-mono text-xs')} title={row.title}>
            {row.title}
          </span>
        </div>
        {row.detail ? (
          <p className={cx('mt-1 truncate text-xs', row.tone === 'bad' ? 'text-bad' : 'text-muted')} title={row.detail}>
            {row.detail}
          </p>
        ) : null}
      </div>
      <span className="shrink-0 text-xs text-muted tabular-nums">{timeAgo(row.at)}</span>
      <span className="flex size-4 shrink-0 items-center">
        <OpenLink title={row.title} prefix={prefix} link={row.link} href={row.href} />
      </span>
    </li>
  );
}

// The arrow that opens a row: href is an outside URL, link is a dashboard path under /<org>/.
function OpenLink({ title, prefix, link, href }: { title: string; prefix: string; link?: string | null; href?: string }): ReactNode {
  const props = { 'aria-label': `Open ${title}`, className: 'text-muted transition-colors hover:text-fg' };
  const arrow = <ArrowUpRight className="size-4" />;
  if (href) {
    return (
      <a href={href} target="_blank" rel="noreferrer" {...props}>
        {arrow}
      </a>
    );
  }
  if (!link) return null;
  return (
    <Link to={`/${prefix}/${link}`} {...props}>
      {arrow}
    </Link>
  );
}
