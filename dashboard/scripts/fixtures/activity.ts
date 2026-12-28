// What happened in the org: the audit log, job runs, notifications, CI runs and the daily counts.
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

interface AuditEntry {
  id: number;
  created_at: string;
  source: string;
  action: string;
  org: string | null;
  actor_kind: string;
  actor_id: string | null;
  status: number | null;
  details: { result: string } | null;
}

export interface Notice {
  id: string;
  module: string;
  subject: string;
  message: string;
  link: string;
  kind: string;
  level: string;
  at: string | null;
  resolved_at: string | null;
  resolved_by: string | null;
}

export function activityRoutes(at: At) {
  const { activity, jobs } = buildActivity(at);
  const notifications = buildNotifications(at);
  return {
    [`/api/organizations/${ORG.id}/audit` as const]: { entries: [...activity, ...jobs].sort((first, second) => second.id - first.id) },
    [`/api/dashboard/${ORG.prefix}/notifications` as const]: { notifications, open: notifications.filter((notification) => !notification.resolved_at).length },
    [`/api/dashboard/${ORG.prefix}/ci` as const]: buildCi(at),
    [`/api/dashboard/${ORG.prefix}/trends` as const]: buildTrends(at),
  };
}

// The changes that officers and tokens made, and the jobs that ran, newest first.
export function buildActivity(at: At) {
  const activity = [
    audit(at, 212, -12 * MINUTE, 'PUT /api/organizations/<int:org_id>/modules'),
    audit(at, 211, -48 * MINUTE, 'POST /api/compute/<prefix>/pods/<pod_id>/sessions', { status: 201 }),
    audit(at, 210, -2 * HOUR, 'POST /api/apps/<name>/deploy', { actor_kind: 'token', actor_id: 'rover-deploy', status: 202 }),
    audit(at, 209, -3 * HOUR, 'PUT /api/feeds/<prefix>/feeds/<key>'),
    audit(at, 208, -6 * HOUR, 'POST /api/organizations/<int:org_id>/tokens', { status: 201 }),
    audit(at, 207, -9 * HOUR, 'PUT /api/dashboard/<prefix>/branding'),
    audit(at, 206, -26 * HOUR, 'POST /api/points/<prefix>/import', { status: 201 }),
    audit(at, 205, -2 * DAY, 'PUT /api/organizations/<int:org_id>/secrets/<name>'),
  ];

  const job = (id: number, offset: number, name: string, result: string) =>
    audit(at, id, offset, `job ${name}`, { source: 'job', actor_kind: 'job', actor_id: null, status: null, details: { result } });

  const jobs = [
    job(320, -4 * MINUTE, 'feeds.run_feeds', 'posted 3'),
    job(319, -35 * MINUTE, 'godfather.run_schedules', 'started 1 pod'),
    job(318, -61 * MINUTE, 'auth.clean_tokens', 'ran'),
    job(317, -2 * HOUR, 'calendar.sync', 'synced 14 events'),
    job(316, -5 * HOUR, 'knowledge.crawl', 'failed'),
    job(315, -7 * HOUR, 'feeds.run_feeds', 'posted 1'),
  ];
  return { activity, jobs };
}

// One entry of the audit log. By default an officer of the org made the change and it worked.
export const audit = (at: At, id: number, offset: number, action: string, rest: Partial<AuditEntry> = {}): AuditEntry => ({
  id,
  created_at: at(offset),
  source: 'http',
  action,
  org: 'robotics',
  actor_kind: 'officer',
  actor_id: '1290000000000000101',
  status: 200,
  details: null,
  ...rest,
});

function buildNotifications(at: At): Notice[] {
  const notice = (
    id: string,
    module: string,
    subject: string,
    message: string,
    link: string,
    resolvedOffset: number | null = null,
  ): Notice => ({
    id,
    module,
    subject,
    message,
    link,
    kind: 'problem',
    level: 'error',
    at: null,
    resolved_at: resolvedOffset === null ? null : at(resolvedOffset),
    resolved_by: resolvedOffset === null ? null : 'officer:1290000000000000101',
  });
  const event = (
    id: number,
    module: string,
    subject: string,
    message: string,
    link: string,
    level: string,
    offset: number,
  ): Notice => ({
    ...notice(`event-${id}`, module, subject, message, link),
    kind: 'event',
    level,
    at: at(offset),
  });
  return [
    event(41, 'errors', 'ReadTimeout', 'Exception on /api/compute/robotics/pods [POST]: Read timed out.', 'activity?tab=errors', 'error', -18 * MINUTE),
    event(40, 'godfather', 'Pod started: workshop-a40', 'By an officer or a tool', 'hosting?tab=pods', 'info', -42 * MINUTE),
    event(39, 'jobs', 'Job failed: knowledge.reindex', 'Embeddings answered 401 Unauthorized', 'activity?tab=knowledge', 'error', -3 * HOUR),
    event(38, 'order', 'New order: Robotics hoodie', 'Member: dana · 450 points', 'store', 'info', -5 * HOUR),
    event(37, 'app', 'Deployed: match-scout v1.4.2', 'Healthy after 38 s', 'hosting?tab=services', 'info', -9 * HOUR),
    notice('a1', 'feeds', 'new-grad', 'The feed answered 404 Not Found', 'job-alerts'),
    notice('k1', 'knowledge', 'club/sponsor-packet', 'sponsors.robotics.example.org does not resolve', 'knowledge'),
    notice('k2', 'knowledge', 'asu/parking_rates', 'The page answered 503 Service Unavailable', 'knowledge'),
    notice('p1', 'apps', 'match-scout', 'Health check failed after 5 tries: GET /health answered 502', 'apps', -2 * HOUR),
    notice('c1', 'calendar', 'Calendar sync', 'The Notion database is missing Date (date)', 'calendar'),
  ];
}

function buildCi(at: At) {
  const run = (
    title: string,
    workflow: string,
    branch: string,
    event: string,
    conclusion: string | null,
    offset: number,
    status = 'completed',
  ) => ({
    workflow,
    branch,
    event,
    status,
    conclusion,
    title,
    url: null,
    started_at: at(offset),
  });

  return {
    repos: [
      {
        repo: 'robotics-club/rover-firmware',
        error: null,
        runs: [
          run('Tune PID gains for the drive motors', 'build', 'main', 'push', 'success', -25 * MINUTE),
          run('Add IMU calibration step', 'build', 'imu-calibration', 'pull_request', null, -6 * MINUTE, 'in_progress'),
        ],
      },
      {
        repo: 'robotics-club/website',
        error: null,
        runs: [run('Update the build season schedule', 'deploy', 'main', 'push', 'success', -3 * HOUR)],
      },
      {
        repo: 'robotics-club/match-scout',
        error: null,
        runs: [run('Bump the model version', 'test', 'main', 'push', 'failure', -9 * HOUR)],
      },
    ],
  };
}

// 30 days of made-up daily counts. Weekdays are busier, and a few days have failures.
function buildTrends(at: At) {
  const dates = Array.from({ length: 30 }, (_, index) => at(-(29 - index) * DAY).slice(0, 10));
  const series = (key: string, title: string, unit: string, base: number, spread: number, failEvery = 0) => {
    const days = dates.map((date, index) => {
      const weekday = new Date(`${date}T00:00:00Z`).getUTCDay();
      const busy = weekday === 0 || weekday === 6 ? 0.4 : 1;
      const value = Math.max(0, Math.round((base + spread * Math.sin(index * 1.7 + key.length)) * busy));
      const failed = failEvery && index % failEvery === 3 && value ? Math.ceil(value / 4) : 0;
      return { date, value, failed };
    });
    const sum = (field: 'value' | 'failed') => days.reduce((sum, day) => sum + day[field], 0);
    return { key, title, unit, total: sum('value'), failed: sum('failed'), days };
  };
  return {
    days: 30,
    generated_at: at(0),
    series: [
      series('actions', 'Officer and app actions', 'actions', 14, 8),
      series('jobs', 'Job runs', 'runs', 40, 6, 9),
      series('points', 'Points given', 'points', 60, 45),
      series('orders', 'Store orders', 'orders', 3, 3),
      series('feed_posts', 'Destination posts', 'posts', 9, 7),
    ],
  };
}
