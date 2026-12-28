// Takes screenshots of the built dashboard for the site, with every API call answered from fixtures/.
// Run with npm run screenshots. browser.ts says which Chromium it needs.
// SCREENS takes a comma-separated list of screen names to take only those.

import { mkdirSync, statSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import type { Browser, Page } from 'playwright';
import { answerFrom, DASHBOARD_ROOT, isApiCall, type Responses, withDashboard } from './browser.ts';
import { asuDuoFixtures, fixtures, ORG } from './fixtures/index.ts';

const PORT = 4179;
const OUTPUT_DIR = resolve(DASHBOARD_ROOT, process.env.SCREENSHOT_DIR ?? '../site/public/screenshots');
// SCREENSHOT_WIDTH and SCREENSHOT_HEIGHT take other sizes, such as 390 x 844 for a phone
const VIEWPORT = {
  width: Number(process.env.SCREENSHOT_WIDTH ?? 1440),
  height: Number(process.env.SCREENSHOT_HEIGHT ?? 900),
};
const DEVICE_SCALE = 2;
const WEBP_QUALITY = 0.86;

const THEMES = ['light', 'dark'] as const;
type Theme = (typeof THEMES)[number];

// Each screen is a dashboard path and, optionally, a step that runs before the screenshot and its own fixtures.
// A path that starts with / is from the root, such as /admin; any other path is under the org.
interface Screen {
  name: string;
  path: string;
  fixtures?: () => Responses;
  before?: (page: Page) => Promise<void>;
}

const SCREENS: Screen[] = [
  { name: 'overview', path: '' },
  { name: 'godfather', path: 'godfather' },
  {
    name: 'tokens-scopes',
    path: 'connections',
    before: async (page) => {
      await page.getByRole('button', { name: 'New token' }).click();
      await page.getByRole('button', { name: /^Read only/ }).click();
    },
  },
  {
    name: 'tokens-integrations',
    path: 'connections',
    before: async (page) => {
      await page.getByRole('button', { name: 'New token' }).click();
      await page.getByLabel('google:read').check();
      await page.locator('legend', { hasText: /^Google$/ }).scrollIntoViewIfNeeded();
      await page.mouse.wheel(0, 260);
    },
  },
  {
    name: 'tokens',
    path: 'connections',
    before: async (page) => {
      await page.getByRole('button', { name: 'New token' }).click();
      await page.getByPlaceholder('sparky-engine').fill('events-bot');
      await page.getByRole('button', { name: /^Content/ }).click();
      await page.getByLabel('knowledge:read').check();
      await page.getByLabel('calendar:read').check();
      await page.getByLabel('github:read').check();
      await page.getByPlaceholder('my-org/website, my-org/*').fill('my-org/*');
    },
  },
  {
    name: 'tool-groups',
    path: 'connections',
    before: async (page) => {
      await page.getByRole('heading', { name: 'Tool groups' }).scrollIntoViewIfNeeded();
    },
  },
  {
    name: 'integrations-sign-in',
    path: 'explore?tab=integrations',
    before: async (page) => {
      await page.getByRole('button', { name: 'Sign in with Google' }).scrollIntoViewIfNeeded();
      await page.mouse.wheel(0, -200);
    },
  },
  {
    name: 'asu-signed-out',
    path: 'explore?tab=shared',
    before: async (page) => {
      await page.getByRole('button', { name: 'Sign in to ASU' }).scrollIntoViewIfNeeded();
      await page.mouse.wheel(0, 200);
    },
  },
  {
    name: 'asu-duo',
    path: 'explore?tab=shared',
    fixtures: asuDuoFixtures,
    before: async (page) => {
      await page.getByLabel('Duo code').scrollIntoViewIfNeeded();
      await page.mouse.wheel(0, 200);
    },
  },
  { name: 'activity', path: 'activity' },
  { name: 'explore', path: 'explore' },
  { name: 'explore-shared', path: 'explore?tab=shared' },
  {
    name: 'explore-feeds',
    path: 'explore',
    before: async (page) => {
      await page.getByRole('heading', { name: 'Feeds', exact: true }).scrollIntoViewIfNeeded();
    },
  },
  { name: 'hosting-apps', path: 'hosting' },
  {
    name: 'hosting-app-logs',
    path: 'hosting',
    before: async (page) => {
      await page.getByRole('button', { name: 'vault', exact: true }).click();
      await page.getByRole('button', { name: 'Logs' }).click();
    },
  },
  {
    name: 'superadmin-service',
    path: '/admin/services',
    before: async (page) => {
      await page.getByRole('button', { name: 'crm_server', exact: true }).click();
    },
  },
  {
    name: 'hosting-server-app',
    path: 'hosting',
    before: async (page) => {
      await page.getByRole('button', { name: 'vault', exact: true }).click();
    },
  },
  { name: 'settings', path: 'settings' },
  {
    name: 'settings-limits',
    path: 'settings#limits',
    before: async (page) => {
      await page.getByRole('heading', { name: 'Limits' }).scrollIntoViewIfNeeded();
    },
  },
  { name: 'superadmin', path: '/admin' },
  { name: 'superadmin-shared-apps', path: '/admin/shared-apps' },
  { name: 'superadmin-services', path: '/admin/services' },
  {
    name: 'superadmin-limits',
    path: '/admin/limits',
    before: async (page) => {
      await page.getByRole('button', { name: 'Limits of Data Science Club' }).click();
    },
  },
  { name: 'alerts', path: 'alerts' },
  {
    name: 'job-alerts-new',
    path: 'job-alerts',
    before: async (page) => {
      await page.getByRole('button', { name: 'New feed' }).click();
    },
  },
  { name: 'uptime', path: 'uptime' },
  {
    name: 'uptime-edit',
    path: 'uptime',
    before: async (page) => {
      await page.getByRole('button', { name: 'Edit Parts inventory API' }).click();
    },
  },
  {
    name: 'knowledge-search',
    path: 'knowledge',
    before: async (page) => {
      await page.getByLabel('Search query').fill('When are build nights?');
      await page.getByRole('button', { name: 'Search', exact: true }).click();
      await page.getByText('Full text').first().scrollIntoViewIfNeeded();
    },
  },
  { name: 'knowledge-source', path: 'knowledge/sources/club/build-nights?chunk=c1' },
];

async function main() {
  await withDashboard(PORT, async (browser, baseUrl) => {
    mkdirSync(OUTPUT_DIR, { recursive: true });
    for (const theme of THEMES) await takeScreenshots(browser, baseUrl, theme);
  });
}

async function takeScreenshots(browser: Browser, baseUrl: string, theme: Theme) {
  const context = await browser.newContext({
    baseURL: baseUrl,
    viewport: VIEWPORT,
    deviceScaleFactor: DEVICE_SCALE,
    colorScheme: theme,
    reducedMotion: 'reduce',
  });
  await context.addInitScript((value) => {
    localStorage.setItem('platform.access_token', 'screenshot-placeholder');
    localStorage.setItem('platform.theme', value);
  }, theme);

  // each screen starts from fresh fixtures, so the times on it are always counted from now
  let responses: Responses = {};
  await context.route('**/api/**', (route) => (isApiCall(route, baseUrl) ? answerFrom(route, responses) : route.fallback()));

  const page = await context.newPage();
  for (const screen of selectedScreens()) {
    responses = (screen.fixtures ?? fixtures)();
    await openScreen(page, screen);
    const webp = await toWebp(page, await page.screenshot({ type: 'png' }));
    const file = join(OUTPUT_DIR, `${screen.name}-${theme}.webp`);
    writeFileSync(file, webp);
    console.log(`${file} ${Math.round(statSync(file).size / 1024)} KB`);
  }
  await context.close();
}

function selectedScreens() {
  const names = process.env.SCREENS?.split(',').filter(Boolean) ?? [];
  return names.length ? SCREENS.filter((screen) => names.includes(screen.name)) : SCREENS;
}

async function openScreen(page: Page, screen: Screen) {
  await page.goto(pathOf(screen));
  await page.waitForLoadState('networkidle');
  if (screen.before) await screen.before(page);
  await page.evaluate(() => document.fonts.ready);
  // the pointer goes to the corner, so nothing on the page shows its hover state
  await page.mouse.move(0, VIEWPORT.height - 1);
}

function pathOf({ path }: Screen) {
  if (path.startsWith('/')) return path;
  return path ? `/${ORG.prefix}/${path}` : `/${ORG.prefix}`;
}

// Playwright only writes png and jpeg, so the page itself draws the png on a canvas and saves it as webp.
async function toWebp(page: Page, png: Buffer) {
  const webpBase64 = await page.evaluate(
    async ({ pngBase64, quality }) => {
      const image = new Image();
      image.src = `data:image/png;base64,${pngBase64}`;
      await image.decode();
      const canvas = document.createElement('canvas');
      canvas.width = image.width;
      canvas.height = image.height;
      canvas.getContext('2d')!.drawImage(image, 0, 0);
      return canvas.toDataURL('image/webp', quality).split(',')[1];
    },
    { pngBase64: png.toString('base64'), quality: WEBP_QUALITY },
  );
  return Buffer.from(webpBase64, 'base64');
}

await main();
