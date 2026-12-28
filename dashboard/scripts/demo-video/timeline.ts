// The timeline: everything the director writes down while it drives the app, each at a time on the video clock.
// The renderer only reads this, so the two passes share nothing else. Times are in seconds.

import {
  clampProgress,
  easeCamera,
  easeInOut,
  FRAME,
  interpolate,
  type Point,
  POINTER_START,
  pointOnCurve,
  toScene,
} from './layout.ts';

export interface Timeline {
  shots: Shot[];
  moves: PointerMove[];
  clicks: Click[];
  captions: Caption[];
  drags: Drag[];
  cameraMoves: CameraMove[];
}

// A screenshot that shows from its time on, with a cross-fade of fade seconds from the one before.
interface Shot {
  time: number;
  url: string;
  fade: number;
  title: string;
}

// The pointer goes from one app point to another on a curve that bends towards the control point.
interface PointerMove {
  start: number;
  end: number;
  from: Point;
  control: Point;
  to: Point;
}

interface Click extends Point {
  time: number;
}

// The end is null while the caption still shows.
interface Caption {
  text: string;
  keys: string[] | null;
  start: number;
  end: number | null;
}

// A file that hangs on the pointer. The end is null while the drag goes on.
interface Drag {
  label: string;
  start: number;
  end: number | null;
}

// The scene point in the middle of the frame, and how close the camera is.
interface Camera {
  zoom: number;
  x: number;
  y: number;
}

interface CameraMove {
  time: number;
  duration: number;
  from: Camera;
  to: Camera;
}

// All that the compositor page needs to draw one frame.
export interface FrameState {
  screenshot: string;
  previousScreenshot: string | null;
  // how far the cross-fade from the previous screenshot is
  fade: number;
  nextScreenshots: string[];
  title: string;
  camera: Camera;
  intro: number;
  pointer: Point & { press: number; opacity: number };
  ripples: (Point & { radius: number; opacity: number })[];
  dragged: (Point & { label: string; opacity: number }) | null;
  caption: { text: string; keys: string[]; opacity: number } | null;
  closing: number;
}

const INTRO_SECONDS = 0.7;
const CLOSING_FADE_SECONDS = 0.8;
const RIPPLE_SECONDS = 0.55;
const PRESS_DEPTH = 0.16;
const PRESS_SECONDS = 0.07;
const RELEASE_SECONDS = 0.2;
const DRAG_FADE_SECONDS = 0.2;
const CAPTION_FADE_IN_SECONDS = 0.28;
const CAPTION_FADE_OUT_SECONDS = 0.2;
// The compositor loads the next screenshots early, so a frame never waits for its image.
const SCREENSHOTS_AHEAD = 3;

export const newTimeline = (): Timeline => ({
  shots: [],
  moves: [],
  clicks: [],
  captions: [],
  drags: [],
  cameraMoves: [],
});

// The state of the frame at a time. The closing card comes in at endAt, after the story.
export function frameAt(timeline: Timeline, time: number, endAt: number): FrameState {
  const index = lastStarted(timeline.shots, time);
  const shot = timeline.shots[index];
  const fade = shot.fade ? clampProgress((time - shot.time) / shot.fade) : 1;
  const previous = fade < 1 && index > 0 ? timeline.shots[index - 1] : null;
  const closing = clampProgress((time - endAt) / CLOSING_FADE_SECONDS);
  const pointer = toScene(pointerAt(timeline, time));
  return {
    screenshot: shot.url,
    previousScreenshot: previous?.url ?? null,
    fade,
    nextScreenshots: timeline.shots.slice(index + 1, index + 1 + SCREENSHOTS_AHEAD).map((next) => next.url),
    title: shot.title,
    camera: cameraAt(timeline, time),
    intro: easeCamera(clampProgress(time / INTRO_SECONDS)),
    pointer: { ...pointer, press: pressAt(timeline, time), opacity: 1 - closing },
    ripples: ripplesAt(timeline, time),
    dragged: draggedAt(timeline, time, pointer),
    caption: time < endAt ? captionAt(timeline, time, endAt) : null,
    closing,
  };
}

export function cameraAt(timeline: Timeline, time: number): Camera {
  const move = timeline.cameraMoves.findLast((move) => move.time <= time);
  if (!move) return { zoom: 1, x: FRAME.width / 2, y: FRAME.height / 2 };
  const progress = easeCamera(clampProgress((time - move.time) / move.duration));
  // the zoom goes through its logarithm: 1 to 2 then feels as fast as 2 to 4
  const zoom = Math.exp(interpolate(Math.log(move.from.zoom), Math.log(move.to.zoom), progress));
  return {
    zoom,
    x: interpolate(move.from.x, move.to.x, progress),
    y: interpolate(move.from.y, move.to.y, progress),
  };
}

// The index of the last shot that started by this time, or the first one.
function lastStarted(shots: Shot[], time: number) {
  return Math.max(0, shots.findLastIndex((shot) => shot.time <= time));
}

// Where the pointer is, in app points. Between two moves it rests where the last one ended.
function pointerAt(timeline: Timeline, time: number): Point {
  const move = timeline.moves.findLast((move) => move.start <= time);
  if (!move) return POINTER_START;
  if (time >= move.end) return move.to;
  const progress = easeInOut((time - move.start) / (move.end - move.start));
  return pointOnCurve(move.from, move.control, move.to, progress);
}

// How big the pointer is: a click presses it down to 0.84 of its size, then lets it go.
function pressAt(timeline: Timeline, time: number) {
  const depths = activeClicks(timeline, time).map(({ age }) =>
    age < PRESS_SECONDS ? age / PRESS_SECONDS : clampProgress(1 - (age - PRESS_SECONDS) / RELEASE_SECONDS),
  );
  return 1 - PRESS_DEPTH * Math.max(0, ...depths);
}

// The rings that grow out of each click and fade.
function ripplesAt(timeline: Timeline, time: number) {
  return activeClicks(timeline, time).map(({ click, age }) => {
    const progress = clampProgress(age / RIPPLE_SECONDS);
    return { ...toScene(click), radius: 6 + 26 * (1 - (1 - progress) ** 3), opacity: 1 - progress };
  });
}

function activeClicks(timeline: Timeline, time: number) {
  return timeline.clicks
    .map((click) => ({ click, age: time - click.time }))
    .filter(({ age }) => age >= 0 && age <= RIPPLE_SECONDS);
}

// The file on the pointer, a little below and to the right of it.
function draggedAt(timeline: Timeline, time: number, pointer: Point) {
  const drag = timeline.drags.findLast((drag) => time >= drag.start && time <= (drag.end ?? Infinity) + DRAG_FADE_SECONDS);
  if (!drag) return null;
  const fadeIn = clampProgress((time - drag.start) / DRAG_FADE_SECONDS);
  const fadeOut = clampProgress(((drag.end ?? Infinity) + DRAG_FADE_SECONDS - time) / DRAG_FADE_SECONDS);
  return { x: pointer.x + 16, y: pointer.y + 22, label: drag.label, opacity: Math.min(fadeIn, fadeOut) };
}

function captionAt(timeline: Timeline, time: number, endAt: number) {
  const caption = timeline.captions.findLast((caption) => time >= caption.start && time < (caption.end ?? endAt));
  if (!caption) return null;
  const fadeIn = clampProgress((time - caption.start) / CAPTION_FADE_IN_SECONDS);
  const fadeOut = clampProgress(((caption.end ?? endAt) - time) / CAPTION_FADE_OUT_SECONDS);
  return { text: caption.text, keys: caption.keys ?? [], opacity: Math.min(fadeIn, fadeOut) };
}
