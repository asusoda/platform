// Every page has a docs page that exists and one short line of description, so each header has a Docs link.
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { ADMIN_PAGES } from './admin/registry';
import { PAGES } from './registry';

const ROOT = resolve(__dirname, '../../..');
const DOCS = resolve(ROOT, 'docs');
const SITE_PAGES = resolve(__dirname, '../../../site/content/docs');

// The file in the repo that a docs page of the site comes from, as site/scripts/sync-docs.ts maps them.
function docsFile(page: string): string {
  const [section, slug] = page.split('/');
  if (!slug) return resolve(SITE_PAGES, `${section}.mdx`);
  return section === 'modules' ? resolve(DOCS, 'modules', `${slug}.md`) : resolve(DOCS, `${slug}.md`);
}

// The anchor that the docs site gives a heading.
const anchor = (heading: string) =>
  heading
    .toLowerCase()
    .replace(/[^a-z0-9 -]/g, '')
    .trim()
    .replace(/ +/g, '-');

// The switch keys of the API: OPTIONAL_MODULES in modules/organizations/service.py and each <module>.<name> of
// SUBMODULES in modules/manifest.py.
function switchKeys(): string[] {
  const block = (file: string, name: string) => {
    const text = readFileSync(resolve(ROOT, file), 'utf8');
    return text.slice(text.indexOf(`${name} = {`), text.indexOf('\n}\n', text.indexOf(`${name} = {`)));
  };
  const modules = [...block('modules/organizations/service.py', 'OPTIONAL_MODULES').matchAll(/^ {4}"([a-z_]+)":/gm)].map((match) => match[1]);
  const subs = [...block('modules/manifest.py', 'SUBMODULES').matchAll(/^ {4}"([a-z_]+)": \(([^)]*)\)/gm)].flatMap((match) =>
    [...match[2].matchAll(/"([a-z_]+)"/g)].map((name) => `${match[1]}.${name[1]}`),
  );
  return [...modules, ...subs];
}

// The test file of each org page, by its path. A new page needs its test, and a line here.
const PAGE_TESTS: Record<string, string> = {
  '': 'overview/overview.test.tsx',
  explore: 'explore/explore.test.tsx',
  'explore/:module': 'explore/module-page.test.tsx',
  points: 'points/points.test.tsx',
  store: 'store/store.test.tsx',
  knowledge: 'knowledge/knowledge.test.tsx',
  'knowledge/sources/*': 'knowledge/knowledge.test.tsx',
  'job-alerts': 'feeds/feeds.test.tsx',
  hackathons: 'feeds/feeds.test.tsx',
  calendar: 'calendar/calendar.test.tsx',
  uptime: 'uptime/uptime.test.tsx',
  leetcode: 'leetcode/leetcode.test.tsx',
  godfather: 'godfather/pods.test.tsx',
  hosting: 'hosting/hosting.test.tsx',
  alerts: 'alerts/alerts.test.tsx',
  connections: 'connections/connections.test.tsx',
  activity: 'activity/activity.test.tsx',
  settings: 'settings/settings.test.tsx',
};

const entries = [...PAGES.map((page) => ({ space: 'org', ...page })), ...ADMIN_PAGES.map((page) => ({ space: 'admin', ...page }))];

describe('page registry', () => {
  it.each(entries.map((entry) => [`${entry.space} ${entry.path || 'home'}`, entry] as const))('%s links a docs page that exists', (_, entry) => {
    const [page, hash] = entry.docs.split('#');
    const file = docsFile(page);
    expect(existsSync(file), file).toBe(true);
    if (hash) {
      const headings = readFileSync(file, 'utf8')
        .split('\n')
        .filter((line) => line.startsWith('#'))
        .map((line) => anchor(line.replace(/^#+/, '')));
      expect(headings).toContain(hash);
    }
  });

  it('gates pages by switch keys that the API has', () => {
    const keys = switchKeys();
    expect(keys).toContain('points.store');
    for (const page of PAGES) {
      for (const module of [page.module ?? []].flat()) expect(keys, page.path).toContain(module);
    }
  });

  it.each(PAGES.map((page) => [page.path || 'home', page] as const))('%s has a test file', (_, page) => {
    const file = PAGE_TESTS[page.path];
    expect(file, `add the test of ${page.path || 'home'} to PAGE_TESTS`).toBeTruthy();
    expect(existsSync(resolve(__dirname, file)), file).toBe(true);
  });

  it('gives each sidebar page one short line of description', () => {
    for (const entry of entries.filter((entry) => !('hidden' in entry && entry.hidden) && entry.path)) {
      expect(entry.description, entry.path).toBeTruthy();
      expect(entry.description!.length, entry.path).toBeLessThanOrEqual(60);
      expect(entry.description!.split('. ').length, entry.path).toBe(1);
    }
  });
});
