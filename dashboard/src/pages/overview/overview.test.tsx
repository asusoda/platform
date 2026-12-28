// @vitest-environment jsdom
import { cleanup, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { Overview } from '../../lib/types';
import { BASE, openApp, serve, stubBrowser } from '../../test/app';

const overview: Overview = {
  organization: { id: 1, name: 'SoDA', prefix: 'soda', branding: { logo_url: null, accent_color: null, website_url: null } },
  modules: [],
  sections: {
    members: { total: 1234 },
    points: { total: 500, last_30_days: 40 },
    storefront: { products: 3, pending_orders: 2 },
    godfather: { pods: [], sessions: [] },
    feeds: {
      feeds: [
        { key: 'internships', kind: 'github_jobs', module: 'feeds', enabled: true, every_hours: 3, last_run_at: null, last_error: null, posted_7_days: 9 },
      ],
    },
    apps: { apps: [{ name: 'hermes', provider: 'runpod', repo: null, tag: 'v1', status: 'healthy', deployed_at: null, error: null }] },
    knowledge: { sources: 12, crawled: 10, failing: [] },
    tokens: { tokens: [], cli_tokens: 0 },
  },
  problems: [],
  activity: [],
  jobs: [],
  generated_at: new Date().toISOString(),
};

const page = {
  ...BASE,
  '/api/dashboard/soda/overview': overview,
  '/api/dashboard/soda/ci': { repos: [] },
  '/api/dashboard/soda/notifications': {
    open: 1,
    notifications: [
      { id: 'e1', module: 'uptime', subject: 'Website down', message: 'Status 503', link: 'uptime', kind: 'event', level: 'error', at: new Date().toISOString(), resolved_at: null, resolved_by: null },
    ],
  },
};

beforeEach(() => {
  tokens.set('test-token');
  stubBrowser();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokens.clear();
});

describe('overview page', () => {
  it('shows the counts, apps, feeds and the open problems', async () => {
    serve(page);
    openApp('/soda');
    expect(await screen.findByText('1.2K')).toBeTruthy();
    expect(screen.getByText('hermes')).toBeTruthy();
    expect(screen.getByText('internships')).toBeTruthy();
    expect(screen.getByText('1 problem needs attention')).toBeTruthy();
    expect(screen.getByText('No sessions scheduled.')).toBeTruthy();
  });

  it('shows the error with a retry when the overview does not load', async () => {
    serve(BASE);
    openApp('/soda');
    expect(await screen.findByText('not found')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Try again|Retry/ })).toBeTruthy();
  });
});
