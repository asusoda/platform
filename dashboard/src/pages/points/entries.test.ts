import { describe, expect, it } from 'vitest';
import { groupEntries } from './entries';

describe('groupEntries', () => {
  it('puts a purchase and its refund in one order group, apart from an event of the same day', () => {
    const entry = (id: number, points: number, event: string | null, timestamp: string) => ({ id, points, event, awarded_by_officer: null, timestamp, last_updated: null });
    const groups = groupEntries([entry(1, -30, 'Storefront Purchase - Order #7', '2026-10-02'), entry(2, 30, 'Refund - Order #7', '2026-10-03'), entry(3, 5, null, '2026-10-01')]);
    expect(groups.map((group) => [group.label, group.order, group.total])).toEqual([
      ['Order #7', 7, 0],
      ['No event', null, 5],
    ]);
  });
});
