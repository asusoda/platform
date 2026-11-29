// @vitest-environment jsdom
import { cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { CatalogModule, Integration } from '../../lib/types';
import { BASE, openApp, serve, stubBrowser } from '../../test/app';

const module = (overrides: Partial<CatalogModule>): CatalogModule => ({
  name: 'uptime',
  title: 'Uptime',
  description: 'Checks sites.',
  category: 'Automations',
  parent: null,
  switchable: true,
  enabled: true,
  ready: true,
  needs: [],
  submodules: [],
  shared_content: [],
  limits: [],
  ...overrides,
});

const github: Integration = {
  key: 'github',
  title: 'GitHub',
  description: 'Repos and CI runs.',
  docs: null,
  fields: [{ name: 'github_token', label: 'Token', hint: '', kind: 'text', secret: true, optional: false, set: false, value: null, updated_at: null }],
  editable: true,
  source: null,
  metered_by: [],
  testable: true,
  used_by: [],
};

const page = {
  ...BASE,
  '/api/dashboard/soda/modules': {
    categories: ['Automations', 'Members'],
    modules: [module({}), module({ name: 'points', title: 'Points', description: 'Members and their points.', category: 'Members' })],
    layers: [],
  },
  '/api/dashboard/soda/submodules': { submodules: [] },
  '/api/dashboard/soda/integrations': { integrations: [github], secrets_key: true },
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

describe('explore page', () => {
  it('lists the features and finds one by name', async () => {
    const user = userEvent.setup();
    serve(page);
    openApp('/soda/explore');
    expect(await screen.findByText('Checks sites.')).toBeTruthy();
    expect(screen.getByText('Members and their points.')).toBeTruthy();
    await user.type(screen.getByPlaceholderText('Search features'), 'uptime');
    expect(screen.queryByText('Members and their points.')).toBeNull();
    await user.clear(screen.getByPlaceholderText('Search features'));
    await user.type(screen.getByPlaceholderText('Search features'), 'nothing like it');
    expect(await screen.findByText('No feature matches')).toBeTruthy();
  });

  it('lists the integrations on their tab', async () => {
    serve(page);
    openApp('/soda/explore?tab=integrations');
    expect(await screen.findByText('GitHub')).toBeTruthy();
    expect(screen.getByText('Repos and CI runs.')).toBeTruthy();
  });

  it('shows the error when the catalog does not load', async () => {
    serve(BASE);
    openApp('/soda/explore');
    expect((await screen.findAllByText('not found')).length).toBeGreaterThan(0);
  });
});
