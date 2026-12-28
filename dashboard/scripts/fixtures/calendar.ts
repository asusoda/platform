// The calendar sync with its upcoming events, and the daily LeetCode post.
import { buildOrgDetail, ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

export function calendarRoutes(at: At) {
  const org = buildOrgDetail(at);
  const events = buildEvents(at);
  return {
    [`/api/calendar/${ORG.prefix}/events` as const]: {
      status: 'success',
      organization_id: ORG.id,
      organization_name: ORG.name,
      events,
      total_events: events.length,
    },
    [`/api/organizations/${ORG.id}/calendar` as const]: {
      notion_database_id: org.notion_database_id,
      google_calendar_id: org.google_calendar_id,
      calendar_sync_enabled: true,
      last_sync_at: org.last_sync_at,
      sync_cron: null,
      default_sync_cron: '0 6 * * *',
      last_attempt_at: at(-40 * MINUTE),
      last_error: 'The Notion database is missing Date (date)',
      missing_properties: ['Date (date)', 'Location (select)'],
    },
    [`/api/organizations/${ORG.id}/leetcode` as const]: {
      settings: { channel_id: '1290000000000000777', role_ping: '1290000000000000778', daily_time: '09:00' },
      enabled: true,
    },
  };
}

// Upcoming events from the Notion database. An event with only a date lasts all day.
function buildEvents(at: At) {
  return [
    { id: 'n-1', title: 'Build night', start: at(2 * DAY), end: at(2 * DAY + 3 * HOUR), location: 'Engineering Center, room 210' },
    { id: 'n-2', title: 'Intro to CAD workshop', start: at(5 * DAY), end: at(5 * DAY + 2 * HOUR), location: 'Library makerspace' },
    { id: 'n-3', title: 'General meeting', start: at(8 * DAY), end: at(8 * DAY + HOUR), location: 'Student union, ballroom B' },
    { id: 'n-4', title: 'Rover field test', start: at(12 * DAY).slice(0, 10) },
    { id: 'n-5', title: 'Build night', start: at(9 * DAY), end: at(9 * DAY + 3 * HOUR), location: 'Engineering Center, room 210' },
  ];
}
