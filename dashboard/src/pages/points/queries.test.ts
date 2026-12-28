import { QueryClient } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import type { PointsMember } from '../../lib/types';
import { addToTotals, type MembersBody, refreshPoints } from './queries';

const person = (id: number, email: string, points: number) => ({ id, uuid: `u-${id}`, email, username: null, points }) as PointsMember;

describe('addToTotals', () => {
  it('adds the points to each awarded member in the cached list, found by email in any case', () => {
    const client = new QueryClient();
    client.setQueryData<MembersBody>(['points', 'soda', 'members'], { total_users: 2, users: [person(1, 'ada@asu.edu', 10), person(2, 'bo@asu.edu', 5)] });
    addToTotals(client, 'soda', ['ADA@asu.edu'], 7);
    expect(client.getQueryData<MembersBody>(['points', 'soda', 'members'])?.users.map((user) => user.points)).toEqual([17, 5]);
  });
});

describe('refreshPoints', () => {
  it('marks every page with a points total of the org as stale, and no other org', () => {
    const client = new QueryClient();
    for (const key of [['points', 'soda', 'members'], ['overview', 'soda'], ['store', 'soda', 'orders'], ['member-store', 'soda', 'profile'], ['points', 'ais', 'members']])
      client.setQueryData(key, {});
    refreshPoints(client, 'soda');
    const stale = client.getQueryCache().getAll().filter((query) => query.isStale()).map((query) => query.queryKey.join('/'));
    expect(stale.sort()).toEqual(['member-store/soda/profile', 'overview/soda', 'points/soda/members', 'store/soda/orders']);
  });
});
