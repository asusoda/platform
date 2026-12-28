// @vitest-environment jsdom
import { cleanup, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { PointEntry, PointsMember } from '../../lib/types';
import { BASE, moduleOff, openApp, requests, serve, stubBrowser } from '../../test/app';

const member = (overrides: Partial<PointsMember>): PointsMember => ({
  id: 1,
  uuid: 'u1',
  name: 'Alice',
  username: 'alice',
  email: 'alice@asu.edu',
  asu_id: null,
  academic_standing: null,
  major: null,
  discord_linked: true,
  points: 50,
  joined_at: null,
  created_at: null,
  ...overrides,
});

const entry = (overrides: Partial<PointEntry>): PointEntry => ({
  id: 1,
  points: 5,
  event: 'GBM',
  awarded_by_officer: 'officer',
  timestamp: '2026-11-20T18:00:00Z',
  last_updated: null,
  user_id: 1,
  organization_id: 1,
  ...overrides,
});

const page = {
  ...BASE,
  '/api/points/soda/users': { total_users: 2, users: [member({}), member({ id: 2, name: null, username: 'bob', email: 'bob@asu.edu', discord_linked: false })] },
  '/api/points/soda/get_points': [entry({}), entry({ id: 2, user_id: 2 }), entry({ id: 3, event: 'Hack Night', points: 10 })],
  '/api/points/soda/imports': { imports: [] },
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

describe('points page', () => {
  it('lists the members with their Discord link', async () => {
    serve(page);
    openApp('/soda/points');
    expect(await screen.findByText('Alice')).toBeTruthy();
    expect(screen.getByText('bob')).toBeTruthy();
    expect(screen.getByText('not linked')).toBeTruthy();
  });

  it('groups the entries by event and deletes an event after the question', async () => {
    const user = userEvent.setup();
    serve({ ...page, 'DELETE /api/points/soda/delete_points': { deleted: 1 } });
    openApp('/soda/points?tab=events');
    expect(await screen.findByText('Hack Night')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Delete the entries of GBM' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(dialog.textContent).toContain('2 entries');
    expect(requests).not.toContain('DELETE /api/points/soda/delete_points');
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }));
    // One request for each member with an entry of the event
    await vi.waitFor(() => expect(requests.filter((request) => request === 'DELETE /api/points/soda/delete_points')).toHaveLength(2));
  });

  it('says when there is no member or event', async () => {
    serve({ ...page, '/api/points/soda/users': { total_users: 0, users: [] }, '/api/points/soda/get_points': [] });
    openApp('/soda/points');
    expect(await screen.findByText('No members yet')).toBeTruthy();
  });

  it('shows the error when the members do not load', async () => {
    serve(BASE);
    openApp('/soda/points');
    expect((await screen.findAllByText('not found')).length).toBeGreaterThan(0);
  });

  it('says the module is off', async () => {
    serve({ ...BASE, ...moduleOff('points') });
    openApp('/soda/points');
    expect(await screen.findByText('Points is off')).toBeTruthy();
  });
});
