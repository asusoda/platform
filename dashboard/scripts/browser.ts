// What the scripts share: the built dashboard on a local port, a Chromium to open it, and fixtures that answer the API.
// They need Chromium for Playwright (npx playwright install chromium), or PLAYWRIGHT_CHROMIUM set to a Chromium
// binary, for example when the installed browser does not match the Playwright version.

import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import type { Browser, Route } from 'playwright';
import { preview } from 'vite';

// The body of each API path.
export type Responses = Record<string, unknown>;

export const DASHBOARD_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');

// Serves dist/ on the port, opens a browser, and closes both when run ends or fails.
export async function withDashboard(port: number, run: (browser: Browser, baseUrl: string) => Promise<void>) {
  const server = await preview({ root: DASHBOARD_ROOT, preview: { port, strictPort: true }, logLevel: 'warn' });
  const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM || undefined });
  try {
    await run(browser, `http://localhost:${port}`);
  } finally {
    await browser.close();
    await new Promise((done) => server.httpServer.close(done));
  }
}

// The dashboard serves its own files from its own port. Every other request is a call to the API.
export const isApiCall = (route: Route, baseUrl: string) => new URL(route.request().url()).origin !== baseUrl;

export function answerFrom(route: Route, responses: Responses) {
  const { pathname } = new URL(route.request().url());
  const body = responses[pathname];
  // the 404 names the path, so a page that reads something new says which fixture is missing
  if (body === undefined) return route.fulfill({ status: 404, json: { error: `No fixture for ${pathname}` } });
  return route.fulfill({ status: 200, json: body });
}
