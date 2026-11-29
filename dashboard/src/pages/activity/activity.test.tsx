// @vitest-environment jsdom
import { cleanup, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { AuditEntry, ErrorGroup } from '../../lib/types';
import { BASE, openApp, serve, stubBrowser } from '../../test/app';

const now = new Date().toISOString();

const entry = (overrides: Partial<AuditEntry>): AuditEntry => ({
  id: 1,
  created_at: now,
  source: 'api',
  action: 'points.award',
  org: 'soda',
  actor_kind: 'officer',
  actor_id: 'alice',
  status: 200,
  details: null,
  ...overrides,
});

const error: ErrorGroup = {
  id: 3,
  source: 'worker',
  org: 'soda',
  kind: 'KeyError',
  message: "'repo'",
  location: 'modules/feeds/service.py:120',
  route: null,
  stack: null,
  count: 4,
  first_seen: now,
  last_seen: now,
  resolved_at: null,
  resolved_by: null,
  context: { job: 'feeds.run_due' },
};

const activity = {
  ...BASE,
  '/api/organizations/1/audit': {
    entries: [entry({}), entry({ id: 2, action: 'job feeds.run_due', actor_kind: 'job', details: { result: 'failed' } })],
  },
  '/api/dashboard/soda/knowledge/runs': { runs: [] },
  '/api/dashboard/soda/alerts/deliveries': { deliveries: [] },
  '/api/dashboard/soda/ci': { repos: [] },
  '/api/dashboard/soda/notifications': { open: 0, notifications: [] },
  '/api/dashboard/soda/errors': { errors: [error], open: 1, events: 4, webhook_set: false },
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

describe('activity page', () => {
  it('merges changes and job runs into the timeline', async () => {
    serve(activity);
    openApp('/soda/activity');
    expect(await screen.findByText('points.award')).toBeTruthy();
    expect(screen.getByText('job feeds.run_due')).toBeTruthy();
    expect(screen.getByText('failed')).toBeTruthy();
  });

  it('says when nothing happened yet', async () => {
    serve({ ...activity, '/api/organizations/1/audit': { entries: [] } });
    openApp('/soda/activity');
    expect(await screen.findByText('Nothing here yet')).toBeTruthy();
  });

  it('lists the open errors on the Errors tab', async () => {
    serve(activity);
    openApp('/soda/activity?tab=errors');
    expect(await screen.findByText(": 'repo'")).toBeTruthy();
    expect(screen.getByText('KeyError')).toBeTruthy();
  });

  it('lists the changes on the Changes tab', async () => {
    serve(activity);
    openApp('/soda/activity?tab=changes');
    expect(await screen.findByText('points.award')).toBeTruthy();
  });

  it('says when the org has no CI repository', async () => {
    serve(activity);
    openApp('/soda/activity?tab=ci');
    expect(await screen.findByText('No repositories')).toBeTruthy();
  });
});
