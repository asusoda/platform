import { describe, expect, it } from 'vitest';
import { matchesModule, moduleLabel, notificationModule } from './modules';
import type { CatalogModule } from './types';

const points: CatalogModule = {
  name: 'points',
  title: 'Points',
  description: 'Points and event check-ins.',
  category: 'Members',
  parent: null,
  switchable: true,
  enabled: true,
  ready: true,
  needs: [{ key: 'discord', label: 'Discord bot', kind: 'integration', optional: false, connected: true }],
  submodules: [{ key: 'points.store', title: 'Store', description: 'Merch paid with points', shared: false, enabled: true }],
  shared_content: [{ name: 'asu', key: 'knowledge.asu', title: 'ASU', description: 'Campus pages' }],
  limits: [],
};

describe('matchesModule', () => {
  it('matches every module when the search is empty', () => {
    expect(matchesModule(points, '  ')).toBe(true);
  });

  it('matches the title, the category, a need, a sub-module and shared content, with no case', () => {
    expect(matchesModule(points, 'poin')).toBe(true);
    expect(matchesModule(points, 'MEMBERS')).toBe(true);
    expect(matchesModule(points, 'discord')).toBe(true);
    expect(matchesModule(points, 'store')).toBe(true);
    expect(matchesModule(points, 'asu')).toBe(true);
  });

  it('does not match other text', () => {
    expect(matchesModule(points, 'leetcode')).toBe(false);
  });

  it('matches a layer, which has no category', () => {
    expect(matchesModule({ ...points, name: 'hosting', title: 'Hosting', category: null }, 'host')).toBe(true);
  });
});

describe('module names', () => {
  it('names the sub-modules and the old keys of older notifications', () => {
    expect(moduleLabel('points.store')).toBe('Store');
    expect(moduleLabel('bot.leetcode')).toBe('LeetCode');
    expect(notificationModule('order')).toBe('points.store');
    expect(notificationModule('apps')).toBe('hosting');
  });
});
