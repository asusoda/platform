// @vitest-environment jsdom
import { cleanup, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import { BASE, openApp, requests, serve, SODA, stubBrowser } from '../../test/app';

const page = {
  ...BASE,
  '/api/organizations/1': { ...SODA, description: 'Software Developers Association', is_active: true, officer_role_id: '2', created_at: null, updated_at: null },
  '/api/dashboard/soda/branding': { logo_url: null, accent_color: null, website_url: null },
  '/api/dashboard/soda/integrations': { integrations: [] },
  '/api/organizations/1/secrets': {
    configured: true,
    secrets: [{ name: 'alert_webhook_errors', description: 'Discord webhook for errors', set: false }],
  },
  '/api/organizations/1/limits': { limits: [] },
  'PUT /api/organizations/1/settings': {},
  'PUT /api/organizations/1/secrets/alert_webhook_errors': {},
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

describe('settings page', () => {
  it('saves a new description', async () => {
    const user = userEvent.setup();
    serve(page);
    openApp('/soda/settings');
    const box = await screen.findByDisplayValue('Software Developers Association');
    await user.type(box, ' at ASU');
    await user.click(within(box.closest('form') as HTMLElement).getByRole('button', { name: /Save/ }));
    await vi.waitFor(() => expect(requests).toContain('PUT /api/organizations/1/settings'));
  });

  it('sets a secret', async () => {
    const user = userEvent.setup();
    serve(page);
    openApp('/soda/settings');
    expect(await screen.findByText('not set')).toBeTruthy();
    const input = screen.getByLabelText('New value for alert_webhook_errors');
    await user.type(input, 'https://discord.com/api/webhooks/1/x');
    await user.click(within(input.closest('form') as HTMLElement).getByRole('button', { name: 'Save' }));
    await vi.waitFor(() => expect(requests).toContain('PUT /api/organizations/1/secrets/alert_webhook_errors'));
  });

  it('says when the server cannot keep secrets', async () => {
    serve({ ...page, '/api/organizations/1/secrets': { configured: false, secrets: [] } });
    openApp('/soda/settings');
    expect(await screen.findByText(/SECRETS_KEY is not set/)).toBeTruthy();
  });
});
