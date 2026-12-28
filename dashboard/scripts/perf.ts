// Measures the dashboard with long lists: largeFixtures() answers every API call.
// Run with npm run perf. It builds, serves dist/ with vite preview and prints the time of each step and the
// long tasks (main thread blocked for 50 ms or more) during the step. browser.ts says which Chromium it needs.

import type { Browser, Page } from 'playwright';
import { answerFrom, isApiCall, type Responses, withDashboard } from './browser.ts';
import { ORG } from './fixtures/index.ts';
import { largeFixtures } from './fixtures/large.ts';

declare global {
  interface Window {
    // The durations of the long tasks since the last call to takeLongTasks(), in ms.
    longTasks: number[];
  }
}

interface StepResult {
  step: string;
  ms: number;
  longTasks: number;
  blockedMs: number;
  maxTaskMs: number;
  worstFrameMs?: number;
}

const PORT = 4186;
const VIEWPORT = { width: 1440, height: 900 };
const SCROLL_STEP_PX = 400;
// The pause after a step, so the long tasks that it leaves behind are still counted.
const SETTLE_MS = 100;
const KEY_DELAY_MS = 30;

async function main() {
  await withDashboard(PORT, async (browser, baseUrl) => {
    const page = await openDashboard(browser, baseUrl);
    const results = [
      ...(await measureKnowledge(page)),
      ...(await measurePoints(page)),
      await measure(page, 'activity: open 1,000 entries', async () => {
        await page.goto(`/${ORG.prefix}/activity`);
        await page.locator('main li').first().waitFor();
      }),
      await measure(page, 'store: open 600 orders', async () => {
        await page.goto(`/${ORG.prefix}/store?tab=orders`);
        await firstRow(page).waitFor();
      }),
    ];
    console.table(results);
  });
}

// Opens the overview once first, so the steps do not measure the first load of the app.
async function openDashboard(browser: Browser, baseUrl: string) {
  const context = await browser.newContext({ baseURL: baseUrl, viewport: VIEWPORT });
  await context.addInitScript(() => {
    localStorage.setItem('platform.access_token', 'perf-placeholder');
    window.longTasks = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) window.longTasks.push(entry.duration);
    }).observe({ type: 'longtask', buffered: true });
  });
  const responses: Responses = largeFixtures();
  await context.route('**/api/**', (route) => (isApiCall(route, baseUrl) ? answerFrom(route, responses) : route.fallback()));

  const page = await context.newPage();
  await page.goto(`/${ORG.prefix}/`);
  await page.waitForLoadState('networkidle');
  return page;
}

async function measureKnowledge(page: Page) {
  const search = page.getByLabel('Find a source');
  const results = [
    await measure(page, 'knowledge: open', async () => {
      await page.goto(`/${ORG.prefix}/knowledge`);
      await firstRow(page).waitFor();
    }),
    await measure(page, 'knowledge: domain filter', async () => {
      await page.getByRole('tab', { name: /^club/ }).click();
      await page.getByText(/^(?!2,?000 )[\d,]+ of 2,?000 sources/).waitFor();
    }),
    await measure(page, 'knowledge: other domain', async () => {
      await page.getByRole('tab', { name: /^docs/ }).click();
      await page.getByText(/^(?!334 )[\d,]+ of 2,?000 sources/).waitFor();
    }),
    await measure(page, 'knowledge: type in search', async () => {
      await search.pressSequentially('safety', { delay: KEY_DELAY_MS });
      await waitForFewerRows(page, 100);
    }),
  ];
  await search.fill('');
  await page.getByRole('tab', { name: /^All domains/ }).click();
  results.push(await measureScroll(page, 'knowledge: scroll to end'));
  return results;
}

async function measurePoints(page: Page) {
  const search = page.getByLabel('Find a member');
  const results = [
    await measure(page, 'points: open', async () => {
      await page.goto(`/${ORG.prefix}/points`);
      await firstRow(page).waitFor();
    }),
    await measure(page, 'points: type in search', async () => {
      await search.pressSequentially('lena park', { delay: KEY_DELAY_MS });
      await waitForFewerRows(page, 200);
    }),
  ];
  await search.fill('');
  results.push(await measureScroll(page, 'points: scroll to end'));
  return results;
}

const firstRow = (page: Page) => page.locator('tbody tr').first();

const waitForFewerRows = (page: Page, rows: number) =>
  page.waitForFunction((rows) => document.querySelectorAll('tbody tr').length < rows, rows);

async function measure(page: Page, step: string, run: () => Promise<void>): Promise<StepResult> {
  await takeLongTasks(page);
  const start = Date.now();
  await run();
  const ms = Date.now() - start;
  await page.waitForTimeout(SETTLE_MS);
  return { step, ms, ...(await takeLongTasks(page)) };
}

async function measureScroll(page: Page, step: string): Promise<StepResult> {
  let worstFrameMs = 0;
  const result = await measure(page, step, async () => {
    worstFrameMs = await scrollToEnd(page);
  });
  return { ...result, worstFrameMs };
}

// Long tasks since the last call to takeLongTasks().
const takeLongTasks = (page: Page) =>
  page.evaluate(() => {
    const durations = window.longTasks.splice(0);
    return {
      longTasks: durations.length,
      blockedMs: Math.round(durations.reduce((sum, duration) => sum + duration, 0)),
      maxTaskMs: Math.round(Math.max(0, ...durations)),
    };
  });

// Scrolls the page to the end in steps and returns the longest gap between two frames.
const scrollToEnd = (page: Page) =>
  page.evaluate(async (stepPx) => {
    let worst = 0;
    let last = performance.now();
    const end = document.documentElement.scrollHeight - innerHeight;
    for (let top = 0; top <= end + stepPx; top += stepPx) {
      scrollTo(0, top);
      await new Promise((done) => requestAnimationFrame(done));
      const now = performance.now();
      worst = Math.max(worst, now - last);
      last = now;
    }
    return Math.round(worst);
  }, SCROLL_STEP_PX);

await main();
