// Alert destinations, the events they can get, and the messages that were sent.
import { buildFeeds } from './feeds.ts';
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

const ALERT_EVENTS = [
  ['errors', 'Errors', 'A new error, or a resolved error that comes back. At most 30 messages an hour.', null],
  ['job.failed', 'Failed job runs', 'A background job for the org fails, such as a crawl or a reindex.', null],
  ['pod.started', 'Pods started', 'A pod starts or restarts, by an officer, a tool or its schedule.', 'godfather'],
  ['pod.stopped', 'Pods stopped', 'A pod stops or is terminated, by an officer, a tool or its schedule.', 'godfather'],
  ['app.deployed', 'App deploys', 'An app deploy ends: healthy, or failed with the reason.', null],
  ['order.created', 'Store orders', 'A member places an order in the store.', 'points.store'],
  ['member.joined', 'New members', 'A person joins the org at sign-in, through a form or a CSV import. A Discord member sync does not send it.', null],
  ['knowledge.crawl_failed', 'Knowledge crawl failures', 'A crawl of a knowledge source fails.', null],
  ['monitor.down', 'Monitors down', 'An uptime monitor finds its address down.', 'uptime'],
  ['monitor.up', 'Monitors up', 'An uptime monitor that was down finds its address up again.', 'uptime'],
  ['asu.session_expired', 'ASU sign-in expired', 'The saved ASU sign-in expired. An officer signs in again on the Integrations page.', null],
  ['leetcode.post_failed', 'LeetCode post failures', 'The bot could not post the daily LeetCode question. Sent once a day.', 'bot.leetcode'],
  ['calendar.sync_failed', 'Calendar sync failures', 'A sync of the Notion events to Google Calendar fails, such as for a missing Notion property.', 'calendar'],
].map(([key, label, description, module]) => ({ key, label, description, module }));

export function alertRoutes(at: At) {
  const webhooks = buildWebhooks(at);
  return {
    [`/api/dashboard/${ORG.prefix}/alerts` as const]: {
      webhooks,
      events: ALERT_EVENTS,
      kinds: [{ key: 'discord', label: 'Discord', example: 'https://discord.com/api/webhooks/...' }],
      feeds: buildFeeds(at).map(({ key, kind, enabled, destination_id, webhook_set, last_run_at, last_error }) => ({ key, kind, enabled, destination_id, webhook_set, last_run_at, last_error })),
      secrets_key: true,
    },
    [`/api/dashboard/${ORG.prefix}/alerts/deliveries` as const]: {
      deliveries: [
        [6, 1, 'event', 'errors', 'KeyError in points.award', 'sent', null, null, -38 * MINUTE],
        [5, null, 'leetcode', 'org:1', 'Daily LeetCode: Two Sum', 'sent', null, 'https://discord.com/channels/1/2/3', -90 * MINUTE],
        [4, 5, 'feed', 'internships', 'New Job: Acme Robotics', 'sent', null, null, -100 * MINUTE],
        [3, 2, 'event', 'pod.started', 'Pod gpu-1 started', 'sent', null, null, -2 * HOUR - 5 * MINUTE],
        [12, null, 'leetcode', 'org:1', 'Daily LeetCode: Longest Palindromic Substring', 'sent', null, 'https://discord.com/channels/1/2/4', -1 * DAY - 90 * MINUTE],
        [10, null, 'leetcode', 'org:1', 'Daily LeetCode: Merge Intervals', 'sent', null, 'https://discord.com/channels/1/2/5', -2 * DAY - 60 * MINUTE],
        [11, null, 'leetcode', 'org:1', 'Daily LeetCode: Merge Intervals', 'failed', 'DiscordUnavailable: Discord answered 503', null, -2 * DAY - 90 * MINUTE],
        [2, 3, 'event', 'order.created', 'New store order #418', 'failed', 'Discord refused the message with status 404', null, -5 * DAY],
        [1, 3, 'test', 'test', `Test from ${ORG.name}`, 'sent', null, null, -6 * DAY],
      ].map(([id, destination_id, source, ref, title, status, error, message_url, ago]) => ({
        id,
        destination_id,
        source,
        ref,
        title,
        status,
        error,
        message_url,
        created_at: at(ago as number),
      })),
      next: null,
    },
    ...Object.fromEntries(
      webhooks.map((webhook) => [
        `/api/dashboard/${ORG.prefix}/alerts/${webhook.id}/test`,
        { ok: true, message: 'Sent. Look for the message in the channel.' },
      ]),
    ),
  };
}

function buildWebhooks(at: At) {
  const webhook = (
    id: number,
    name: string,
    hint: string,
    events: string[],
    enabled: boolean,
    lastSent: number,
    lastError: string | null,
    created: number,
    by: string,
  ) => ({
    id,
    name,
    kind: 'discord',
    url_hint: `discord.com ...${hint}`,
    events,
    enabled,
    last_sent_at: at(lastSent),
    last_error: lastError,
    created_at: at(created),
    created_by: `officer:${by}`,
  });
  return [
    webhook(1, 'Errors', '4410', ['errors', 'job.failed', 'knowledge.crawl_failed'], true, -38 * MINUTE, null, -40 * DAY, 'ava'),
    webhook(2, 'Infra', '9027', ['pod.started', 'pod.stopped', 'app.deployed'], true, -2 * HOUR, null, -21 * DAY, 'daniel'),
    webhook(3, 'Store desk', '3315', ['order.created', 'member.joined'], true, -5 * DAY, 'Discord refused the message with status 404', -60 * DAY, 'maya'),
    webhook(4, 'Old ops channel', '7781', ['errors'], false, -45 * DAY, null, -120 * DAY, 'ava'),
    webhook(5, 'Careers', '6120', ['knowledge.crawl_failed'], true, -4 * MINUTE, null, -30 * DAY, 'maya'),
  ];
}
