// @vitest-environment jsdom
import { cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { UptimeMonitor } from '../../lib/types';
import { BASE, moduleOff, openApp, requests, serve, stubBrowser } from '../../test/app';

const monitor = (overrides: Partial<UptimeMonitor>): UptimeMonitor => ({
  id: 1,
  name: 'Website',
  target_kind: 'url',
  target: 'https://thesoda.io',
  expected_status: '2xx',
  timeout_seconds: 10,
  interval_minutes: 5,
  enabled: true,
  state: 'up',
  state_since: null,
  last_checked_at: null,
  last_check: { checked_at: '2026-11-28T10:00:00Z', up: true, status_code: 200, latency_ms: 120, error: null },
  uptime_24h: 1,
  uptime_7d: 0.99,
  recent: [],
  ...overrides,
});

const monitors = [
  monitor({}),
  monitor({
    id: 2,
    name: 'API',
    state: 'down',
    last_check: { checked_at: '2026-11-28T10:00:00Z', up: false, status_code: 503, latency_ms: 40, error: 'Status 503' },
  }),
  monitor({ id: 3, name: 'Old site', enabled: false }),
];

beforeEach(() => {
  tokens.set('test-token');
  stubBrowser();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokens.clear();
});

describe('uptime page', () => {
  it('lists the monitors with their state and counts', async () => {
    serve({ ...BASE, '/api/uptime/soda/monitors': { monitors } });
    openApp('/soda/uptime');
    expect(await screen.findByText('Website')).toBeTruthy();
    expect(screen.getByText('Status 503')).toBeTruthy();
    expect(screen.getAllByText('Paused')).toHaveLength(2);
    expect(screen.getByText('40 ms')).toBeTruthy();
  });

  it('checks a monitor now', async () => {
    const user = userEvent.setup();
    serve({ ...BASE, '/api/uptime/soda/monitors': { monitors }, 'POST /api/uptime/soda/monitors/2/check': {} });
    openApp('/soda/uptime');
    await user.click(await screen.findByRole('button', { name: 'Check API now' }));
    await vi.waitFor(() => expect(requests).toContain('POST /api/uptime/soda/monitors/2/check'));
  });

  it('says when there is no monitor', async () => {
    serve({ ...BASE, '/api/uptime/soda/monitors': { monitors: [] } });
    openApp('/soda/uptime');
    expect(await screen.findByText('No monitors')).toBeTruthy();
  });

  it('shows the error when the monitors do not load', async () => {
    serve(BASE);
    openApp('/soda/uptime');
    expect(await screen.findByText('not found')).toBeTruthy();
  });

  it('says the module is off', async () => {
    serve({ ...BASE, ...moduleOff('uptime') });
    openApp('/soda/uptime');
    expect(await screen.findByText('Uptime is off')).toBeTruthy();
    expect(requests).not.toContain('GET /api/uptime/soda/monitors');
  });
});
