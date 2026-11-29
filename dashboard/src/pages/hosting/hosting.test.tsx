// @vitest-environment jsdom
import { cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { App, AppDeployment } from '../../lib/types';
import { BASE, moduleOff, openApp, requests, serve, stubBrowser } from '../../test/app';

const deployment = (overrides: Partial<AppDeployment>): AppDeployment => ({
  id: 1,
  tag: 'v1',
  status: 'healthy',
  actor: null,
  error: null,
  manifest_ref: null,
  started_at: '2026-11-28T10:00:00Z',
  finished_at: null,
  ...overrides,
});

const app = (overrides: Partial<App>): App => ({
  name: 'hermes',
  kind: 'agent',
  description: 'The club agent',
  url: 'https://hermes.example.org',
  host: 'runpod',
  provider: 'runpod',
  manifest: {},
  repo: null,
  manifest_path: null,
  pod_id: null,
  current_tag: 'v1',
  latest_deployment: deployment({}),
  updated_at: null,
  ...overrides,
});

const apps = [
  app({}),
  app({ name: 'site', kind: 'site', url: null, description: null, latest_deployment: deployment({ status: 'failed', error: 'Health check failed' }) }),
];

const hosting = {
  ...BASE,
  '/api/dashboard/soda/apps': { apps },
  '/api/dashboard/soda/hosting/providers': { providers: [{ name: 'runpod', title: 'RunPod', integration: 'runpod', configured: true }] },
  '/api/dashboard/soda/integrations': { integrations: [] },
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

describe('hosting page', () => {
  it('groups the apps by kind with their last deploy', async () => {
    serve(hosting);
    openApp('/soda/hosting');
    expect(await screen.findByText('hermes')).toBeTruthy();
    expect(screen.getByText('Agents')).toBeTruthy();
    expect(screen.getByText('Sites')).toBeTruthy();
    expect(screen.getByText('Health check failed')).toBeTruthy();
    expect(screen.getByText('hermes.example.org')).toBeTruthy();
  });

  it('opens an app and reads its deployments', async () => {
    const user = userEvent.setup();
    serve({
      ...hosting,
      '/api/dashboard/soda/apps/hermes': { ...apps[0], deployments: [deployment({})] },
      '/api/dashboard/soda/apps/hermes/pod': { pod: null },
    });
    openApp('/soda/hosting');
    await user.click(await screen.findByText('hermes'));
    await vi.waitFor(() => expect(requests).toContain('GET /api/dashboard/soda/apps/hermes'));
  });

  it('says when there is no app, and when the list does not load', async () => {
    serve({ ...hosting, '/api/dashboard/soda/apps': { apps: [] } });
    openApp('/soda/hosting');
    expect(await screen.findByText('No apps')).toBeTruthy();
    cleanup();
    serve({ ...BASE, '/api/dashboard/soda/hosting/providers': { providers: [] } });
    openApp('/soda/hosting');
    expect(await screen.findByText('not found')).toBeTruthy();
  });

  it('says the layer is off', async () => {
    serve({ ...BASE, ...moduleOff('hosting') });
    openApp('/soda/hosting');
    expect(await screen.findByText('Hosting is off')).toBeTruthy();
  });
});
