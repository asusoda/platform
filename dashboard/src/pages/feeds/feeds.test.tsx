// @vitest-environment jsdom
import { cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { Feed } from '../../lib/types';
import { BASE, moduleOff, openApp, requests, serve, stubBrowser } from '../../test/app';

const feed = (overrides: Partial<Feed>): Feed => ({
  key: 'internships',
  kind: 'github_jobs',
  config: { repo: 'someone/jobs' },
  every_hours: 3,
  enabled: true,
  destination_id: 1,
  webhook_set: true,
  seeded_at: '2026-11-01T00:00:00Z',
  last_run_at: null,
  last_error: null,
  posted: 4,
  ...overrides,
});

const feeds = [feed({}), feed({ key: 'newgrad', last_error: 'GitHub answered 404' }), feed({ key: 'mlh', kind: 'hackathons', config: {} })];

beforeEach(() => {
  tokens.set('test-token');
  stubBrowser();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokens.clear();
});

describe('feed pages', () => {
  it('shows only the job feeds on Job alerts, and runs one now', async () => {
    const user = userEvent.setup();
    serve({ ...BASE, '/api/feeds/soda/feeds': { feeds }, 'POST /api/feeds/soda/feeds/internships/run': { queued: true } });
    openApp('/soda/job-alerts');
    expect(await screen.findByText('internships')).toBeTruthy();
    expect(screen.getByText('GitHub answered 404')).toBeTruthy();
    expect(screen.queryByText('mlh')).toBeNull();
    expect(screen.getByText('2 feeds')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Run internships now' }));
    await vi.waitFor(() => expect(requests).toContain('POST /api/feeds/soda/feeds/internships/run'));
  });

  it('shows only the hackathon feeds on Hackathons', async () => {
    serve({ ...BASE, '/api/feeds/soda/feeds': { feeds } });
    openApp('/soda/hackathons');
    expect(await screen.findByText('mlh')).toBeTruthy();
    expect(screen.queryByText('internships')).toBeNull();
  });

  it('says when there is no feed, and when the feeds do not load', async () => {
    serve({ ...BASE, '/api/feeds/soda/feeds': { feeds: [] } });
    openApp('/soda/job-alerts');
    expect(await screen.findByText('No feeds yet')).toBeTruthy();
    cleanup();
    serve(BASE);
    openApp('/soda/job-alerts');
    expect(await screen.findByText('not found')).toBeTruthy();
  });

  it('says the module is off', async () => {
    serve({ ...BASE, ...moduleOff('feeds') });
    openApp('/soda/hackathons');
    expect(await screen.findByText('Hackathons is off')).toBeTruthy();
  });
});
