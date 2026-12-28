// The second pass: draws each frame of the timeline in the compositor page, and lets ffmpeg make the video files.

import { execFileSync, spawn } from 'node:child_process';
import { mkdirSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import type { Browser, Page } from 'playwright';
import { compositorHtml } from './compositor.ts';
import { FPS, FRAME } from './layout.ts';
import { frameAt, type Timeline } from './timeline.ts';

// The video plays the recorded timeline this many times faster. The closing card plays at normal speed.
const PLAYBACK_SPEED = Number(process.env.DEMO_WARP ?? 1.35);
const CLOSING_SECONDS = 2.8;
const POSTER_AT_SECONDS = 0.9;
// Quality of the files: a lower number is better and bigger.
const H264_CRF = process.env.DEMO_CRF ?? '23';
const VP9_CRF = process.env.DEMO_VP9_CRF ?? '36';
const KEYFRAME_EVERY = FPS * 4;
const FFMPEG_OPTIONS = ['-y', '-loglevel', 'error'];

export const videoSeconds = (storyEnd: number) => storyEnd / PLAYBACK_SPEED + CLOSING_SECONDS;

// Draws every frame and returns the path of a near-lossless file, from which encode() makes the small ones.
export async function render(browser: Browser, timeline: Timeline, storyEnd: number, workDir: string) {
  const context = await browser.newContext({ viewport: FRAME, deviceScaleFactor: 1 });
  const page = await openCompositor(await context.newPage(), workDir);
  const master = join(workDir, 'master.mkv');
  const encoder = startMasterEncoder(master);
  const frames = Math.round(videoSeconds(storyEnd) * FPS);
  const started = Date.now();
  for (let frame = 0; frame < frames; frame++) {
    const time = storyTimeAt(frame / FPS, storyEnd);
    await page.evaluate((state) => window.drawFrame(state), frameAt(timeline, time, storyEnd));
    await encoder.write(await page.screenshot({ type: 'png' }));
    if (frame % (FPS * 5) === 0) console.log(`frame ${frame}/${frames} (${Math.round((Date.now() - started) / 1000)} s)`);
  }
  await encoder.finish();
  await context.close();
  return master;
}

// Writes the files of the landing page.
export function encode(master: string, outputDir: string, workDir: string) {
  mkdirSync(outputDir, { recursive: true });
  const mp4 = join(outputDir, 'platform-demo.mp4');
  const webm = join(outputDir, 'platform-demo.webm');
  const poster = join(outputDir, 'poster.webp');

  const h264 = `-an -c:v libx264 -preset veryslow -tune animation -crf ${H264_CRF} -pix_fmt yuv420p -g ${KEYFRAME_EVERY} -movflags +faststart`;
  runFfmpeg('-i', master, ...h264.split(' '), mp4);

  // VP9 looks at the whole video first, then spends the bits where the picture moves
  const vp9 = `-an -c:v libvpx-vp9 -b:v 0 -crf ${VP9_CRF} -pix_fmt yuv420p -row-mt 1 -tile-columns 2 -g ${KEYFRAME_EVERY}`;
  const passLog = ['-passlogfile', join(workDir, 'vp9')];
  runFfmpeg('-i', master, ...vp9.split(' '), ...passLog, ...'-pass 1 -deadline good -cpu-used 4 -f null'.split(' '), '/dev/null');
  runFfmpeg('-i', master, ...vp9.split(' '), ...passLog, ...'-pass 2 -deadline good -cpu-used 1'.split(' '), webm);

  runFfmpeg('-ss', POSTER_AT_SECONDS.toFixed(3), '-i', master, ...'-frames:v 1 -c:v libwebp -quality 90'.split(' '), poster);
  for (const file of [mp4, webm, poster]) console.log(`${file} ${Math.round(statSync(file).size / 1024)} KB`);
}

// The story plays faster than it was recorded, the closing card after it does not.
function storyTimeAt(videoTime: number, storyEnd: number) {
  const time = videoTime * PLAYBACK_SPEED;
  return time < storyEnd ? time : storyEnd + (videoTime - storyEnd / PLAYBACK_SPEED);
}

async function openCompositor(page: Page, workDir: string) {
  const file = join(workDir, 'compositor.html');
  writeFileSync(file, compositorHtml());
  await page.goto(pathToFileURL(file).href);
  await page.evaluate(() => document.fonts.ready);
  return page;
}

// An ffmpeg that takes the frames as png images on its standard input.
function startMasterEncoder(file: string) {
  const input = `-f image2pipe -framerate ${FPS} -c:v png -i -`;
  const output = '-c:v libx264 -preset veryfast -crf 4 -pix_fmt yuv444p';
  const ffmpeg = spawn('ffmpeg', [...FFMPEG_OPTIONS, ...input.split(' '), ...output.split(' '), file], {
    stdio: ['pipe', 'inherit', 'inherit'],
  });
  const closed = new Promise<void>((resolve, reject) => {
    ffmpeg.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited with ${code}`))));
  });
  return {
    // waits when ffmpeg is slower than the screenshots, so the frames do not pile up in memory
    async write(png: Buffer) {
      if (!ffmpeg.stdin.write(png)) await new Promise((resolve) => ffmpeg.stdin.once('drain', resolve));
    },
    async finish() {
      ffmpeg.stdin.end();
      await closed;
    },
  };
}

function runFfmpeg(...options: string[]) {
  execFileSync('ffmpeg', [...FFMPEG_OPTIONS, ...options], { stdio: 'inherit' });
}
