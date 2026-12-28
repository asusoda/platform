// Uptime monitors with the last 30 checks of each.
import { buildApps } from './hosting.ts';
import { ORG } from './org.ts';
import { type At, DAY, MINUTE } from './time.ts';

interface MonitorSpec {
  id: number;
  name: string;
  target_kind: 'url' | 'app';
  target: string;
  interval_minutes: number;
  enabled: boolean;
  latency_ms: number;
  uptime_24h: number;
  uptime_7d: number;
  // the checks that were down, where 0 is the oldest of the 30
  downChecks?: number[];
  // what a failed check answered. Without it the check got no answer at all
  downStatus?: { status_code: number; error: string };
}

const CHECKS = 30;
const NO_ANSWER = { status_code: null, error: 'No answer in 10 seconds' };

export function uptimeRoutes(at: At) {
  return {
    [`/api/uptime/${ORG.prefix}/monitors` as const]: { monitors: buildMonitors(at) },
    [`/api/uptime/${ORG.prefix}/targets` as const]: { apps: buildApps(at).map((app) => ({ name: app.name, url: app.url })) },
  };
}

function buildMonitors(at: At) {
  const specs: MonitorSpec[] = [
    { id: 3, name: 'Docs site', target_kind: 'url', target: 'https://docs.robotics.example.org', interval_minutes: 10, enabled: false, latency_ms: 98, uptime_24h: 100, uptime_7d: 100 },
    { id: 2, name: 'Match scout', target_kind: 'app', target: 'match-scout', interval_minutes: 5, enabled: true, latency_ms: 241, uptime_24h: 99.31, uptime_7d: 99.72, downChecks: [11, 12] },
    {
      id: 4,
      name: 'Parts inventory API',
      target_kind: 'app',
      target: 'parts-inventory',
      interval_minutes: 5,
      enabled: true,
      latency_ms: 310,
      uptime_24h: 97.22,
      uptime_7d: 99.1,
      downChecks: [26, 27, 28, 29],
      downStatus: { status_code: 503, error: 'Status 503, expected 2xx' },
    },
    { id: 5, name: 'Rover telemetry', target_kind: 'app', target: 'rover-telemetry', interval_minutes: 1, enabled: true, latency_ms: 187, uptime_24h: 100, uptime_7d: 99.98 },
    { id: 1, name: 'Website', target_kind: 'url', target: 'https://robotics.example.org', interval_minutes: 5, enabled: true, latency_ms: 122, uptime_24h: 100, uptime_7d: 99.95, downChecks: [3] },
  ];
  return specs.map((spec) => buildMonitor(at, spec));
}

function buildMonitor(at: At, { latency_ms, downChecks = [], downStatus, ...monitor }: MonitorSpec) {
  const interval = monitor.interval_minutes * MINUTE;
  const recent = Array.from({ length: CHECKS }, (_, index) => {
    const checked_at = at(-(CHECKS - 1 - index) * interval - 20_000);
    if (downChecks.includes(index)) return { checked_at, up: false, latency_ms: null, ...(downStatus ?? NO_ANSWER) };
    // each check is a few ms faster or slower than the one before, so the bars are not all the same
    return { checked_at, up: true, status_code: 200, latency_ms: latency_ms + ((index * 37) % 23) - 11, error: null };
  });
  const last = recent[CHECKS - 1];
  return {
    ...monitor,
    expected_status: '2xx',
    timeout_seconds: 10,
    state: last.up ? 'up' : 'down',
    state_since: at(last.up ? -3 * DAY : -4 * interval),
    last_checked_at: last.checked_at,
    last_check: last,
    recent,
  };
}
