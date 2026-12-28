// The director: drives the app with a real mouse and keyboard, and writes the timeline of the video.
// It has a video clock of its own (time, in seconds) that only moves when a method moves it. So the video does not
// depend on how fast this machine is, and frames are never dropped or doubled.

import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import type { Locator, Page } from 'playwright';
import {
  type Box,
  clamp,
  easeInOut,
  FPS,
  FRAME,
  interpolate,
  type Point,
  POINTER_START,
  SAFE_CENTER_Y,
  seededRandom,
  toScene,
  VIEWPORT,
  WINDOW_SCALE,
} from './layout.ts';
import { cameraAt, newTimeline } from './timeline.ts';

// What the pointer moves to or the camera zooms on: a CSS selector, a locator or a box in app points.
type Target = string | Locator | Box;

interface ZoomOptions {
  // the most the camera zooms in, and the space around the target (1 is none)
  max?: number;
  padding?: number;
  duration?: number;
  // moves the middle of the picture away from the middle of the target
  dx?: number;
  dy?: number;
}

interface GlideOptions {
  offset?: Point;
  speed?: number;
  // with real false the pointer of the video moves, the mouse of the app does not
  real?: boolean;
  // takes a screenshot when the pointer arrives, for the hover state
  hover?: boolean;
}

interface ClickOptions {
  offset?: Point;
  hover?: boolean;
  // films the transition that the click starts, for this many ms. 0 takes one screenshot of the end state
  animateMs?: number;
  // seconds to wait after the click
  after?: number;
}

const DEFAULT_FADE = 0.16;
const HOVER_FADE = 0.12;
const CAMERA_SECONDS = 0.75;
const MAX_ZOOM = 1.9;
// The captions take this much of the frame height, so a zoomed element must fit in the rest.
const CAPTION_SPACE = 140;

const VISIBLE_TIMEOUT_MS = 8000;
const LOADING_TIMEOUT_MS = 6000;

export class Director {
  readonly page: Page;
  readonly timeline = newTimeline();
  time = 0;

  private readonly shotsDir: string;
  private readonly random = seededRandom(7);
  private pointer = POINTER_START;

  constructor(page: Page, shotsDir: string) {
    this.page = page;
    this.shotsDir = shotsDir;
    mkdirSync(shotsDir, { recursive: true });
  }

  hold(seconds: number) {
    this.time += seconds;
  }

  caption(text: string, keys: string[] | null = null) {
    this.endCaption();
    this.timeline.captions.push({ text, keys, start: this.time + 0.05, end: null });
  }

  endCaption() {
    const last = this.timeline.captions.at(-1);
    if (last && last.end === null) last.end = this.time;
  }

  // Zooms on a target as far as it fits in the frame. It does not wait: the camera moves while the story goes on.
  async zoomTo(target: Target, { max = 1.6, padding = 1.18, duration = CAMERA_SECONDS, dx = 0, dy = 0 }: ZoomOptions = {}) {
    const box = await this.boxOf(target);
    const fitWidth = FRAME.width / (box.width * WINDOW_SCALE * padding);
    const fitHeight = (FRAME.height - CAPTION_SPACE) / (box.height * WINDOW_SCALE * padding);
    const zoom = clamp(Math.min(fitWidth, fitHeight, max), 1, MAX_ZOOM);
    const middle = toScene({ x: box.x + box.width / 2 + dx, y: box.y + box.height / 2 + dy });
    this.moveCamera(zoom, middle, duration);
  }

  zoomOut(duration = CAMERA_SECONDS) {
    this.moveCamera(1, { x: FRAME.width / 2, y: FRAME.height / 2 }, duration);
  }

  private moveCamera(zoom: number, middle: Point, duration: number) {
    // the camera stops at the edge of the frame, so the picture is never outside the background
    const halfWidth = FRAME.width / (2 * zoom);
    const halfHeight = FRAME.height / (2 * zoom);
    const aboveCaption = middle.y + (FRAME.height / 2 - SAFE_CENTER_Y) / zoom;
    const to = {
      zoom,
      x: clamp(middle.x, halfWidth, FRAME.width - halfWidth),
      y: clamp(aboveCaption, halfHeight, FRAME.height - halfHeight),
    };
    this.timeline.cameraMoves.push({ time: this.time, duration, from: cameraAt(this.timeline, this.time), to });
  }

  // Glides the pointer to a target on an eased curve, and returns where it is now.
  async glide(target: Target | Point, { offset = { x: 0, y: 0 }, speed = 1, real = true, hover = true }: GlideOptions = {}) {
    const from = this.pointer;
    const to = isPoint(target) ? target : middleOf(await this.boxOf(target), offset);
    const distance = Math.hypot(to.x - from.x, to.y - from.y);
    if (distance < 2) return to;

    const duration = clamp(0.5 + distance / 2400, 0.55, 0.78) / speed;
    const control = this.bendBetween(from, to, distance);
    this.timeline.moves.push({ start: this.time, end: this.time + duration, from, control, to });
    this.time += duration;
    this.pointer = to;

    const isInApp = to.x >= 0 && to.y >= 0 && to.x < VIEWPORT.width && to.y < VIEWPORT.height;
    if (real && isInApp) {
      await this.page.mouse.move(to.x, to.y);
      if (hover) await this.shot(HOVER_FADE);
    }
    return to;
  }

  // Clicks a target: glides to it, shows a ripple and clicks the app at the same point.
  async click(target: Target, { offset, hover = true, animateMs = 0, after = 0.3 }: ClickOptions = {}) {
    const point = await this.glide(target, { offset, hover });
    this.hold(0.08);
    this.timeline.clicks.push({ time: this.time, ...point });
    const click = () => this.page.mouse.click(point.x, point.y);
    if (animateMs) {
      await this.film(click, animateMs);
    } else {
      await click();
      this.hold(0.06);
      await this.shot(DEFAULT_FADE);
    }
    this.hold(after);
  }

  // Shows a file on the pointer until endDrag().
  startDrag(label: string) {
    this.timeline.drags.push({ label, start: this.time, end: null });
  }

  endDrag() {
    const last = this.timeline.drags.at(-1);
    if (last && last.end === null) last.end = this.time;
  }

  // The curve bends to one side by a part of the distance, because a hand does not move in a straight line.
  private bendBetween(from: Point, to: Point, distance: number): Point {
    const side = this.random() < 0.5 ? -1 : 1;
    const bend = side * clamp(distance * 0.12, 8, 70);
    return {
      x: (from.x + to.x) / 2 - ((to.y - from.y) / distance) * bend,
      y: (from.y + to.y) / 2 + ((to.x - from.x) / distance) * bend,
    };
  }

  // Types text key by key with a natural rhythm. Each key press gets its own screenshot.
  async type(text: string, { keysPerSecond = 22 } = {}) {
    for (const key of text) {
      await this.page.keyboard.type(key);
      await this.shot(0, { settle: false });
      const rhythm = 0.65 + this.random() * 0.7;
      this.time += (1 / keysPerSecond) * rhythm * (key === ' ' ? 1.3 : 1);
    }
    await this.settle(80);
  }

  async press(key: string, { animateMs = 0, after = 0.25 } = {}) {
    const press = () => this.page.keyboard.press(key);
    if (animateMs) {
      await this.film(press, animateMs);
    } else {
      await press();
      await this.shot(DEFAULT_FADE);
    }
    this.hold(after);
  }

  // Scrolls the page until the top of a target is margin pixels under the top of the window.
  async scrollTo(target: string | Locator, { margin = 64, duration = 0.8 } = {}) {
    const top = await this.locate(target).evaluate(
      (element, margin) => element.getBoundingClientRect().top + window.scrollY - margin,
      margin,
    );
    await this.scrollToOffset(top, { duration });
  }

  // Scrolls the page to an offset in pixels, one screenshot per frame.
  async scrollToOffset(offset: number, { duration = 0.8 } = {}) {
    const { top, max } = await this.page.evaluate(() => {
      const { scrollTop, scrollHeight, clientHeight } = document.documentElement;
      return { top: scrollTop, max: scrollHeight - clientHeight };
    });
    const end = clamp(offset, 0, max);
    const frames = Math.max(1, Math.round(duration * FPS));
    for (let frame = 1; frame <= frames; frame++) {
      const nextTop = interpolate(top, end, easeInOut(frame / frames));
      await this.page.evaluate((top) => (document.documentElement.scrollTop = top), nextTop);
      await this.shotOfNextFrame();
    }
    await this.settle(100);
  }

  // Takes a screenshot that shows from now on, with a cross-fade of fade seconds from the one before.
  async shot(fade = 0.14, { settle = true } = {}) {
    if (settle) await this.settle();
    const number = String(this.timeline.shots.length).padStart(4, '0');
    const file = join(this.shotsDir, `${number}.png`);
    await this.page.screenshot({ path: file, type: 'png', caret: 'initial' });
    this.timeline.shots.push({ time: this.time, url: pathToFileURL(file).href, fade, title: await this.page.title() });
  }

  // One frame of a movement: the clock moves by one frame, and nothing fades because the next frame is that close.
  private async shotOfNextFrame() {
    this.time += 1 / FPS;
    await this.shot(0, { settle: false });
  }

  // Runs an action with motion on and takes one screenshot per frame while its CSS transitions play.
  // The transitions are paused and moved forward by the video clock, so their speed does not depend on capture time.
  private async film(action: () => Promise<void>, durationMs: number) {
    await this.page.emulateMedia({ reducedMotion: 'no-preference' });
    await action();
    const frames = Math.ceil((durationMs / 1000) * FPS);
    for (let frame = 1; frame <= frames; frame++) {
      await this.page.evaluate(pauseAnimationsAt, (frame * 1000) / FPS);
      await this.shotOfNextFrame();
    }
    await this.page.evaluate(finishAnimations);
    await this.page.emulateMedia({ reducedMotion: 'reduce' });
    await this.settle(120);
    await this.shot(0.1);
  }

  // Waits for the UI to settle: no loading skeletons, then a short pause for the last render.
  private async settle(pauseMs = 180) {
    await this.page
      .waitForFunction(() => !document.querySelector('.animate-pulse, [aria-label="Loading"]'), null, { timeout: LOADING_TIMEOUT_MS })
      // a page that never stops loading is still worth filming, so this is not an error
      .catch(() => {});
    await this.page.waitForTimeout(pauseMs);
  }

  private locate(target: string | Locator) {
    return typeof target === 'string' ? this.page.locator(target).first() : target.first();
  }

  private async boxOf(target: Target): Promise<Box> {
    if (isBox(target)) return target;
    const locator = this.locate(target);
    await locator.waitFor({ state: 'visible', timeout: VISIBLE_TIMEOUT_MS });
    const box = await locator.boundingBox();
    if (!box) throw new Error(`No box for ${target}`);
    return box;
  }
}

const isBox = (target: Target | Point): target is Box => typeof target === 'object' && 'width' in target;
const isPoint = (target: Target | Point): target is Point => typeof target === 'object' && 'x' in target && !isBox(target);

const middleOf = (box: Box, offset: Point): Point => ({
  x: box.x + box.width / 2 + offset.x,
  y: box.y + box.height / 2 + offset.y,
});

// These two run in the page.
function pauseAnimationsAt(ms: number) {
  for (const animation of document.getAnimations()) {
    animation.pause();
    animation.currentTime = ms;
  }
}

function finishAnimations() {
  for (const animation of document.getAnimations()) {
    const isEndless = animation.effect?.getComputedTiming().iterations === Infinity;
    if (animation.effect && !isEndless) animation.finish();
    else animation.play();
  }
}
