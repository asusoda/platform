// The sizes of the video and the small math that moves things on it.

export interface Point {
  x: number;
  y: number;
}

export interface Box extends Point {
  width: number;
  height: number;
}

// Frames in one second of video.
export const FPS = Number(process.env.DEMO_FPS ?? 30);

// The app viewport in CSS pixels, and the device scale of its screenshots.
export const VIEWPORT = { width: 1440, height: 900 };
export const SCREENSHOT_SCALE = 2;

// The video frame. The app window shows the viewport at WINDOW_SCALE output pixels per CSS pixel when the camera is
// at zoom 1. Points on the frame are called scene points, points in the app are app points.
export const FRAME = { width: 1600, height: 1000 };
export const WINDOW_SCALE = 0.9;
export const TITLE_BAR_HEIGHT = 36;
export const WINDOW: Box = {
  x: (FRAME.width - VIEWPORT.width * WINDOW_SCALE) / 2,
  y: 38,
  width: VIEWPORT.width * WINDOW_SCALE,
  height: VIEWPORT.height * WINDOW_SCALE + TITLE_BAR_HEIGHT,
};

// Where the pointer waits before its first move, in app points.
export const POINTER_START: Point = { x: VIEWPORT.width * 0.7, y: VIEWPORT.height * 0.92 };

// The caption sits under the window. The camera keeps a zoomed element above it.
export const CAPTION_Y = 942;
export const SAFE_CENTER_Y = 452;

export const toScene = (point: Point): Point => ({
  x: WINDOW.x + point.x * WINDOW_SCALE,
  y: WINDOW.y + TITLE_BAR_HEIGHT + point.y * WINDOW_SCALE,
});

export const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

// How far something is, from 0 at the start to 1 at the end.
export const clampProgress = (progress: number) => clamp(progress, 0, 1);

export const interpolate = (from: number, to: number, progress: number) => from + (to - from) * progress;

// Easing turns a steady progress into one that starts and stops softly. The camera one is softer at both ends.
export const easeInOut = (progress: number) =>
  progress < 0.5 ? 4 * progress ** 3 : 1 - (-2 * progress + 2) ** 3 / 2;
export const easeCamera = (progress: number) => progress ** 3 * (progress * (progress * 6 - 15) + 10);

// The point on a curve from one point to another that bends towards the control point (a quadratic Bezier curve).
export function pointOnCurve(from: Point, control: Point, to: Point, progress: number): Point {
  const rest = 1 - progress;
  const along = (axis: 'x' | 'y') =>
    rest * rest * from[axis] + 2 * rest * progress * control[axis] + progress * progress * to[axis];
  return { x: along('x'), y: along('y') };
}

// A small seeded random source, so the typing rhythm is the same on each run.
export function seededRandom(seed: number) {
  const MODULUS = 2 ** 32;
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % MODULUS;
    return state / MODULUS;
  };
}
