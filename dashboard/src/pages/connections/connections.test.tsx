// @vitest-environment jsdom
import { cleanup, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens as auth } from '../../lib/auth';
import type { MachineToken } from '../../lib/types';
import { BASE, openApp, requests, serve, stubBrowser } from '../../test/app';

const token = (overrides: Partial<MachineToken>): MachineToken => ({
  id: 1,
  name: 'ci-bot',
  kind: 'app',
  scopes: ['points:read'],
  limits: {},
  display: 'plat_ab12',
  created_by: null,
  created_at: null,
  expires_at: null,
  last_used_at: null,
  ...overrides,
});

const list = {
  tokens: [token({}), token({ id: 2, name: 'Claude', kind: 'oauth', scopes: ['knowledge:read'] })],
  scopes: { 'points:read': 'Read points' },
  integrations: [],
  mcp: { url: 'https://mcp.example.org/mcp', oauth: true },
};

const page = {
  ...BASE,
  '/api/organizations/1/tokens': list,
  '/api/dashboard/soda/tool-groups': { allowed: null, groups: [] },
};

beforeEach(() => {
  auth.set('test-token');
  stubBrowser();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  auth.clear();
});

describe('connections page', () => {
  it('lists agents and service tokens apart, with the MCP URL', async () => {
    serve(page);
    openApp('/soda/connections');
    expect(await screen.findByText('ci-bot')).toBeTruthy();
    expect(screen.getByText('Claude')).toBeTruthy();
    expect((screen.getByRole('textbox', { name: 'MCP server URL' }) as HTMLInputElement).value).toBe('https://mcp.example.org/mcp');
    expect(screen.getAllByText('plat_ab12…')).toHaveLength(2);
  });

  it('revokes a token after the question', async () => {
    const user = userEvent.setup();
    serve({ ...page, 'DELETE /api/organizations/1/tokens/1': {} });
    openApp('/soda/connections');
    await user.click(await screen.findByRole('button', { name: 'Revoke ci-bot' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(dialog.textContent).toContain('Anything using it stops working');
    await user.click(within(dialog).getByRole('button', { name: /Revoke|Delete/ }));
    await vi.waitFor(() => expect(requests).toContain('DELETE /api/organizations/1/tokens/1'));
  });

  it('says when nothing is connected', async () => {
    serve({ ...page, '/api/organizations/1/tokens': { ...list, tokens: [] } });
    openApp('/soda/connections');
    expect(await screen.findByText('No agents connected')).toBeTruthy();
    expect(screen.getByText('No service tokens')).toBeTruthy();
  });

  it('shows the error when the tokens do not load', async () => {
    serve(BASE);
    openApp('/soda/connections');
    expect((await screen.findAllByText('not found')).length).toBeGreaterThan(0);
  });
});
