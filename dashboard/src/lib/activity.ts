// One timeline of what happened in an org, merged in the browser from the lists that the API already gives.

import { runTone, type Tone } from './format';
import { notificationModule } from './modules';
import type { AuditEntry, CiRepo, Delivery, KnowledgeRun, Notification } from './types';

export type TimelineKind = 'event' | 'error' | 'change' | 'run' | 'post' | 'ci';

export const TIMELINE_KINDS: { value: TimelineKind; label: string }[] = [
  { value: 'event', label: 'Events' },
  { value: 'error', label: 'Errors' },
  { value: 'change', label: 'Changes' },
  { value: 'run', label: 'Runs' },
  { value: 'post', label: 'Posts' },
  { value: 'ci', label: 'CI' },
];

// five lists from five places and every one looks different. so first bring them all into this one shape, and then
// its just: put together, sort, show.
export type TimelineRow = {
  // The source and the key in it, such as audit:12
  id: string;
  at: string;
  kind: TimelineKind;
  module: string;
  title: string;
  detail?: string;
  tone: Tone;
  // A dashboard path relative to /<org>/, or an outside URL
  link?: string;
  href?: string;
};

// Events and errors from the notifications. A problem is a state, not a row with a time, so it is left out.
export function fromNotifications(notifications: Notification[]): TimelineRow[] {
  return notifications
    .filter((notification) => notification.kind === 'event' && notification.at)
    .map((notification) => ({
      id: `notification:${notification.id}`,
      at: notification.at as string,
      kind: notification.module === 'errors' ? 'error' : 'event',
      module: notificationModule(notification.module),
      title: notification.subject,
      detail: notification.message,
      tone: notificationTone(notification),
      link: notification.link || undefined,
    }));
}

function notificationTone(notification: Notification): Tone {
  if (notification.resolved_at) return 'muted';
  return notification.level === 'error' ? 'bad' : 'ok';
}

// The first part of a route that has another name than its module.
const ROUTE_MODULES: Record<string, string> = { compute: 'godfather', apps: 'hosting' };

// The module of an audit row: the job name before the dot, or the module part of the route.
export function auditModule(action: string): string {
  const job = /^job ([a-z_]+)\./.exec(action);
  if (job) return job[1];
  const route = /\/api\/([a-z_]+)\//.exec(action);
  if (!route) return 'organizations';
  return ROUTE_MODULES[route[1]] ?? route[1];
}

// Changes by officers and tokens, and job runs, from the audit log.
export function fromAudit(entries: AuditEntry[]): TimelineRow[] {
  return entries
    .filter((entry) => entry.created_at)
    .map((entry) => {
      const job = entry.actor_kind === 'job';
      const failed = entry.details?.result === 'failed' || (entry.status ?? 0) >= 400;
      return {
        id: `audit:${entry.id}`,
        at: entry.created_at as string,
        kind: job ? 'run' : 'change',
        module: auditModule(entry.action),
        title: entry.action,
        detail: job ? String(entry.details?.result ?? 'ran') : [entry.actor_kind, entry.actor_id].filter(Boolean).join(' ') || entry.source,
        tone: failed ? 'bad' : 'ok',
        link: 'activity?tab=changes',
      };
    });
}

export function fromKnowledgeRuns(runs: KnowledgeRun[]): TimelineRow[] {
  return runs.map((run) => ({
    id: `knowledge:${run.id}`,
    at: run.started_at,
    kind: 'run',
    module: 'knowledge',
    title: `${run.kind === 'upload' ? 'Upload' : 'Crawl'} ${run.source_key}`,
    detail: run.error ?? (run.changed ? `${run.chunks ?? 0} passages` : 'unchanged'),
    tone: run.error ? 'bad' : 'ok',
    link: 'activity?tab=knowledge',
  }));
}

const POST_MODULES: Record<Delivery['source'], string> = { event: 'alerts', feed: 'feeds', leetcode: 'bot.leetcode', test: 'alerts' };

// Messages that Platform posted: feed items, LeetCode posts, events and tests.
export function fromDeliveries(deliveries: Delivery[]): TimelineRow[] {
  return deliveries
    .filter((delivery) => delivery.created_at)
    .map((delivery) => ({
      id: `delivery:${delivery.id}`,
      at: delivery.created_at as string,
      kind: 'post',
      module: POST_MODULES[delivery.source] ?? 'alerts',
      title: delivery.title,
      detail: delivery.error ?? undefined,
      tone: delivery.status === 'failed' ? 'bad' : 'ok',
      link: delivery.message_url ? undefined : 'alerts',
      href: delivery.message_url ?? undefined,
    }));
}

export function fromCi(repos: CiRepo[]): TimelineRow[] {
  return repos.flatMap((repo) =>
    repo.runs
      .filter((run) => run.started_at)
      .map((run, index) => ({
        id: `ci:${repo.repo}:${index}`,
        at: run.started_at as string,
        kind: 'ci' as const,
        module: 'ci',
        title: `${repo.repo}: ${run.title ?? run.workflow ?? 'run'}`,
        detail: [run.workflow, run.branch].filter(Boolean).join(' · ') || undefined,
        tone: runTone(run.status, run.conclusion),
        href: run.url ?? undefined,
      })),
  );
}

// why parse and not just compare the text? "2026-10-08T18:30Z" and "2026-10-08T11:30-07:00" are the same moment,
// but as text they are not.
// Every row, newest first. The sources write times in more than one ISO form, so rows sort by the parsed time.
export function mergeTimeline(...lists: TimelineRow[][]): TimelineRow[] {
  const time = (row: TimelineRow) => Date.parse(row.at) || 0;
  return lists.flat().sort((first, second) => time(second) - time(first) || first.id.localeCompare(second.id));
}
