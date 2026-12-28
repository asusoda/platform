// Points entries, grouped the way the page shows them: by event, and by store order.
import type { PointEntry, PointsHistory } from '../../lib/types';

const DAY_MS = 86_400_000;

// The newest timestamp of a group is in last, and the groups are sorted by it.
type Group<T> = { entries: T[]; total: number; last: string | null };

export type EventGroup = Group<PointEntry> & { event: string };

// The entries of all members for each event, newest event first. Entries with no event are left out.
export function groupByEvent(entries: PointEntry[]): EventGroup[] {
  const groups = new Map<string, EventGroup>();
  for (const entry of entries) {
    if (!entry.event) continue;
    const group = groups.get(entry.event) ?? { event: entry.event, entries: [], total: 0, last: null };
    addEntry(group, entry);
    groups.set(entry.event, group);
  }
  return [...groups.values()].sort((first, second) => newestFirst(first.last, second.last));
}

export type HistoryEntry = PointsHistory['points_history'][number];
// The entries of one event, or of one store order (its purchase and refunds), newest first.
export type EntryGroup = Group<HistoryEntry> & { key: string; label: string; order: number | null };

const ORDER_EVENT = /^(?:Storefront Purchase|Refund) - Order #(\d+)$/;

// you buy a shirt for 50 and return it -> two rows, -50 and +50. next to each other in one group that makes sense,
// spread over the list it looks like a mistake.
// A member's entries grouped by event, newest group first. A store order and its refund make one group.
export function groupEntries(entries: HistoryEntry[]): EntryGroup[] {
  const groups = new Map<string, EntryGroup>();
  for (const entry of entries) {
    const group = emptyGroup(entry.event);
    const known = groups.get(group.key) ?? group;
    addEntry(known, entry);
    groups.set(known.key, known);
  }
  for (const group of groups.values()) group.entries.sort((first, second) => newestFirst(first.timestamp, second.timestamp));
  return [...groups.values()].sort((first, second) => newestFirst(first.last, second.last));
}

function emptyGroup(event: string | null): EntryGroup {
  const empty = { entries: [], total: 0, last: null };
  const order = event ? ORDER_EVENT.exec(event)?.[1] : undefined;
  if (order) return { ...empty, key: `order:${order}`, label: `Order #${order}`, order: Number(order) };
  return { ...empty, key: `event:${event ?? ''}`, label: event ?? 'No event', order: null };
}

function addEntry<T extends { points: number; timestamp: string | null }>(group: Group<T>, entry: T) {
  group.entries.push(entry);
  group.total += entry.points;
  if (entry.timestamp && (!group.last || entry.timestamp > group.last)) group.last = entry.timestamp;
}

// ISO timestamps sort as text. An entry without one goes last.
const newestFirst = (first: string | null, second: string | null) => (second ?? '').localeCompare(first ?? '');

// How many entries gave points in the last 30 days, and the sum of them. Purchases and other minus entries are left out.
export function givenIn30Days(entries: { points: number; timestamp: string | null }[]): { count: number; total: number } {
  const since = Date.now() - 30 * DAY_MS;
  const given = entries.filter((entry) => entry.points > 0 && entry.timestamp && new Date(entry.timestamp).getTime() >= since);
  return { count: given.length, total: given.reduce((sum, entry) => sum + entry.points, 0) };
}

export const entryCount = (value: number) => (value === 1 ? '1 entry' : `${value} entries`);

// +10, -30 or +2.5.
export const signed = (value: number) => `${value > 0 ? '+' : ''}${Number.isInteger(value) ? value : value.toFixed(1)}`;
