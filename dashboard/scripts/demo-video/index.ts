// Records the product demo video of the dashboard for the hero of site/, with every API call answered from
// fixtures/. Run with npm run demo-video. Needs ffmpeg and a Chromium, see browser.ts.
//
// The script works in two passes:
// 1. Record: the director (director.ts) plays the story (story.ts) in the built dashboard with real clicks and key
//    presses. It takes a screenshot each time the UI changes, and writes a timeline (timeline.ts): where the pointer
//    goes, where the camera looks and which caption shows, each at a time on a video clock.
// 2. Render: a second page (compositor.ts) draws each video frame from that timeline, and ffmpeg encodes the frames
//    (render.ts).
// The video clock does not depend on how fast the machine is, so frames are never dropped or doubled.
//
// Output: ../site/public/demo/platform-demo.mp4, platform-demo.webm and poster.webp. DEMO_OUT sets another folder.
// DEMO_FPS sets the frame rate (default 30). DEMO_WORK sets the folder for the screenshots and the master file.
// DEMO_ONLY=record stops after the first pass. DEMO_COPY copies the mp4 to one more path.

import { copyFileSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import type { Browser } from 'playwright';
import { DASHBOARD_ROOT, withDashboard } from '../browser.ts';
import { demoApi } from './api.ts';
import { Director } from './director.ts';
import { SCREENSHOT_SCALE, VIEWPORT } from './layout.ts';
import { encode, render, videoSeconds } from './render.ts';
import { playStory } from './story.ts';

const PORT = 4181;
const OUTPUT_DIR = resolve(DASHBOARD_ROOT, process.env.DEMO_OUT ?? '../site/public/demo');
const WORK_DIR = resolve(process.env.DEMO_WORK ?? join(tmpdir(), 'platform-demo'));
const SHOTS_DIR = join(WORK_DIR, 'shots');

async function main() {
  // screenshots of an earlier run would stay next to the new ones
  rmSync(SHOTS_DIR, { recursive: true, force: true });
  mkdirSync(WORK_DIR, { recursive: true });

  await withDashboard(PORT, async (browser, baseUrl) => {
    const { timeline, storyEnd } = await record(browser, baseUrl);
    if (process.env.DEMO_ONLY === 'record') return;
    const master = await render(browser, timeline, storyEnd, WORK_DIR);
    encode(master, OUTPUT_DIR, WORK_DIR);
    if (process.env.DEMO_COPY) copyFileSync(join(OUTPUT_DIR, 'platform-demo.mp4'), process.env.DEMO_COPY);
  });
}

async function record(browser: Browser, baseUrl: string) {
  const context = await browser.newContext({
    baseURL: baseUrl,
    viewport: VIEWPORT,
    deviceScaleFactor: SCREENSHOT_SCALE,
    colorScheme: 'light',
    reducedMotion: 'reduce',
  });
  // The script runs on every page load, but the story must stay signed in after the first one.
  await context.addInitScript(() => {
    if (sessionStorage.getItem('demo.started')) return;
    sessionStorage.setItem('demo.started', '1');
    localStorage.clear();
    localStorage.setItem('platform.theme', 'light');
  });
  await context.route('**/api/**', demoApi(baseUrl));

  const started = Date.now();
  const director = new Director(await context.newPage(), SHOTS_DIR);
  const storyEnd = await playStory(director);
  await context.close();

  const { timeline } = director;
  const seconds = videoSeconds(storyEnd);
  console.log(`recorded ${timeline.shots.length} screenshots in ${Math.round((Date.now() - started) / 1000)} s; video ${seconds.toFixed(1)} s`);
  // for a look at the times of the captions, without a render
  const summary = { shots: timeline.shots.length, captions: timeline.captions, storyEnd, seconds };
  writeFileSync(join(WORK_DIR, 'timeline.json'), JSON.stringify(summary, null, 2));
  return { timeline, storyEnd };
}

await main();
