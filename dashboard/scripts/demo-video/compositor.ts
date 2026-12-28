// The compositor: a page that draws one frame of the video. The app window sits on a soft background, with the camera
// zoom, the pointer, click ripples, captions and the closing card on top. The renderer calls window.drawFrame() for
// each frame and takes a screenshot of the page.

import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { DASHBOARD_ROOT } from '../browser.ts';
import { CAPTION_Y, FRAME, TITLE_BAR_HEIGHT, VIEWPORT, WINDOW, WINDOW_SCALE } from './layout.ts';
import type { FrameState } from './timeline.ts';

declare global {
  interface Window {
    drawFrame: (state: FrameState) => Promise<void>;
  }
}

const LOGO =
  '<svg viewBox="0 0 24 24" fill="none"><rect x="3" y="15" width="18" height="5" rx="1.5" fill="currentColor"/>' +
  '<rect x="3" y="9" width="18" height="4" rx="1.5" fill="currentColor" opacity="0.55"/>' +
  '<rect x="3" y="4" width="18" height="3" rx="1.5" fill="currentColor" opacity="0.25"/></svg>';

const urlOf = (path: string) => pathToFileURL(join(DASHBOARD_ROOT, path)).href;

// The page is a file on disk with no build step, so its script is plain JavaScript: installDrawFrame() as text.
export const compositorHtml = () => `<!doctype html>
<html><head><meta charset="utf-8"><style>
${styles()}</style></head><body>
${body()}<script>(${installDrawFrame})(${JSON.stringify(FRAME)});</script></body></html>`;

function styles() {
  const fontUrl = urlOf('node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2');
  return `@font-face { font-family: Geist; src: url("${fontUrl}") format("woff2"); font-weight: 100 900; }
* { box-sizing: border-box; margin: 0; }
html, body { width: ${FRAME.width}px; height: ${FRAME.height}px; overflow: hidden; background: #f4f5f8; }
body { font-family: Geist, system-ui, sans-serif; -webkit-font-smoothing: antialiased; }
#stage { position: relative; width: ${FRAME.width}px; height: ${FRAME.height}px; overflow: hidden;
  background:
    radial-gradient(900px 620px at 12% 8%, rgba(147, 197, 253, 0.55), transparent 70%),
    radial-gradient(820px 640px at 92% 96%, rgba(196, 181, 253, 0.45), transparent 70%),
    radial-gradient(700px 500px at 70% 20%, rgba(253, 230, 138, 0.22), transparent 70%),
    linear-gradient(160deg, #f8fafc 0%, #eef1f7 100%); }
#scene { position: absolute; left: 0; top: 0; width: ${FRAME.width}px; height: ${FRAME.height}px; transform-origin: 0 0; will-change: transform; }
#window { position: absolute; left: ${WINDOW.x}px; top: ${WINDOW.y}px; width: ${WINDOW.width}px; height: ${WINDOW.height}px;
  border-radius: 14px; overflow: hidden; background: #f5f5f5;
  box-shadow: 0 0 0 1px rgba(15, 23, 42, 0.09), 0 2px 6px rgba(15, 23, 42, 0.05), 0 28px 70px -18px rgba(15, 23, 42, 0.32); }
#title-bar { position: relative; height: ${TITLE_BAR_HEIGHT}px; display: flex; align-items: center; padding: 0 14px; gap: 8px;
  background: #fbfbfc; border-bottom: 1px solid rgba(15, 23, 42, 0.08); }
#title-bar i { width: 12px; height: 12px; border-radius: 50%; display: block; box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.12); }
#title { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); max-width: 60%;
  display: flex; align-items: center; gap: 7px; height: 22px; padding: 0 12px; border-radius: 6px;
  background: rgba(15, 23, 42, 0.045); color: #52525b; font-size: 12.5px; white-space: nowrap; overflow: hidden; }
#title svg { width: 13px; height: 13px; color: #18181b; flex: none; }
#screen { position: relative; width: ${WINDOW.width}px; height: ${VIEWPORT.height * WINDOW_SCALE}px; }
#screen img { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
#pointer { position: absolute; left: 0; top: 0; width: 34px; height: 34px; transform-origin: 0 0;
  filter: drop-shadow(0 2px 3px rgba(0, 0, 0, 0.28)); }
.ripple { position: absolute; border-radius: 50%; border: 2px solid rgba(37, 99, 235, 0.75); background: rgba(37, 99, 235, 0.16); }
#dragged { position: absolute; display: flex; align-items: center; gap: 10px; padding: 9px 14px 9px 10px; border-radius: 10px;
  background: #fff; color: #18181b; font-size: 14px; font-weight: 500; transform-origin: 0 0;
  box-shadow: 0 0 0 1px rgba(15, 23, 42, 0.08), 0 12px 28px -8px rgba(15, 23, 42, 0.35); }
#dragged b { display: grid; place-items: center; width: 26px; height: 30px; border-radius: 4px; background: #ef4444; color: #fff;
  font-size: 8.5px; font-weight: 700; letter-spacing: 0.02em; }
#caption { position: absolute; left: 50%; top: ${CAPTION_Y}px; display: flex; align-items: center; gap: 10px;
  padding: 11px 22px; border-radius: 999px; white-space: nowrap;
  background: rgba(17, 17, 20, 0.88); color: #fff; font-size: 23px; font-weight: 500; letter-spacing: -0.01em;
  box-shadow: 0 10px 30px -10px rgba(0, 0, 0, 0.45); }
#caption kbd { font: inherit; font-size: 17px; font-weight: 600; min-width: 32px; padding: 3px 9px; border-radius: 7px; text-align: center;
  background: rgba(255, 255, 255, 0.14); box-shadow: inset 0 -2px 0 rgba(255, 255, 255, 0.12); }
#closing { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center;
  background: rgba(246, 247, 250, 0.74); backdrop-filter: blur(16px); color: #0a0a0a; }
#closing .mark { display: flex; align-items: center; gap: 22px; font-size: 92px; font-weight: 600; letter-spacing: -0.035em; }
#closing .mark svg { width: 92px; height: 92px; }
#closing p { margin-top: 18px; font-size: 32px; color: #52525b; letter-spacing: -0.01em; }
#closing .orgs { margin-top: 44px; display: flex; align-items: center; gap: 16px; font-size: 20px; color: #52525b; }
#closing .orgs span { display: flex; }
#closing .orgs img { width: 46px; height: 46px; border-radius: 50%; padding: 7px; box-shadow: 0 0 0 3px #f6f7fa, 0 0 0 4px rgba(0, 0, 0, 0.08); }
#closing .orgs img + img { margin-left: -14px; }
`;
}

function body() {
  const aisLogoUrl = urlOf('public/orgs/ais.svg');
  const sodaLogoUrl = urlOf('public/orgs/soda.svg');
  return `<div id="stage">
  <div id="scene">
    <div id="window">
      <div id="title-bar"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i>
        <div id="title">${LOGO}<span id="title-text">Platform</span></div></div>
      <div id="screen"><img id="previous-screenshot" alt=""><img id="screenshot" alt=""></div>
    </div>
    <div id="ripples"></div>
    <div id="dragged"><b>PDF</b><span id="dragged-label"></span></div>
    <svg id="pointer" viewBox="0 0 34 34"><path d="M7.5 4.4 L7.5 25.8 L12.9 20.9 L16.4 28.9 L20 27.4 L16.6 19.6 L23.8 19.6 Z"
      fill="#111" stroke="#fff" stroke-width="1.9" stroke-linejoin="round"/></svg>
  </div>
  <div id="caption"></div>
  <div id="closing">
    <div class="mark">${LOGO}<span>Platform</span></div>
    <p>Infrastructure for student organizations</p>
    <div class="orgs"><span><img src="${aisLogoUrl}" style="background:#0a0a0a" alt=""><img src="${sodaLogoUrl}" style="background:#fff" alt=""></span>
      Built by AI Society and SoDA at ASU</div>
  </div>
</div>
`;
}

// Runs in the page, so it can only use what is inside it and its argument.
function installDrawFrame(frame: { width: number; height: number }) {
  const CACHED_IMAGES = 24;
  // the tip of the pointer inside its picture, in pixels
  const POINTER_TIP = { x: 7.5, y: 4.4 };

  const element = (id: string) => document.getElementById(id)!;
  const loadedImages = new Map<string, { image: HTMLImageElement; decoded: Promise<void> }>();
  let shownCaption = '';

  window.drawFrame = async (state) => {
    for (const url of state.nextScreenshots) loadImage(url);
    await drawScreenshots(state);
    element('title-text').textContent = state.title;
    drawScene(state);
    drawPointer(state);
    drawDragged(state);
    drawCaption(state);
    drawClosing(state);
  };

  // Keeps the latest images. A screenshot shows for many frames, so most frames find theirs here.
  function loadImage(url: string) {
    const loaded = loadedImages.get(url);
    if (loaded) return loaded;
    const image = new Image();
    image.src = url;
    const entry = { image, decoded: image.decode().catch(() => {}) };
    loadedImages.set(url, entry);
    if (loadedImages.size > CACHED_IMAGES) loadedImages.delete(loadedImages.keys().next().value!);
    return entry;
  }

  async function showImage(id: string, url: string) {
    const { image, decoded } = loadImage(url);
    await decoded;
    const target = element(id) as HTMLImageElement;
    if (target.src !== image.src) target.src = image.src;
    await target.decode().catch(() => {});
  }

  async function drawScreenshots(state: FrameState) {
    if (state.previousScreenshot) await showImage('previous-screenshot', state.previousScreenshot);
    await showImage('screenshot', state.screenshot);
    element('previous-screenshot').style.opacity = state.previousScreenshot ? '1' : '0';
    element('screenshot').style.opacity = String(state.fade);
  }

  // The camera: the point it looks at goes to the middle of the frame. In the intro the window rises and grows a bit.
  function drawScene({ camera, intro }: FrameState) {
    const rise = (1 - intro) * 26;
    const scale = camera.zoom * (0.97 + 0.03 * intro);
    const scene = element('scene');
    scene.style.transform =
      `translate(${frame.width / 2}px,${frame.height / 2 + rise}px) scale(${scale}) translate(${-camera.x}px,${-camera.y}px)`;
    scene.style.opacity = String(intro);
  }

  function drawPointer({ pointer, ripples }: FrameState) {
    const { style } = element('pointer');
    style.transform = `translate(${pointer.x - POINTER_TIP.x}px,${pointer.y - POINTER_TIP.y}px) scale(${pointer.press})`;
    style.opacity = String(pointer.opacity);
    element('ripples').replaceChildren(
      ...ripples.map(({ x, y, radius, opacity }) => {
        const ripple = document.createElement('div');
        ripple.className = 'ripple';
        ripple.style.left = `${x - radius}px`;
        ripple.style.top = `${y - radius}px`;
        ripple.style.width = `${2 * radius}px`;
        ripple.style.height = `${2 * radius}px`;
        ripple.style.opacity = String(opacity);
        return ripple;
      }),
    );
  }

  function drawDragged({ dragged }: FrameState) {
    const { style } = element('dragged');
    style.opacity = String(dragged?.opacity ?? 0);
    if (!dragged) return;
    element('dragged-label').textContent = dragged.label;
    style.transform = `translate(${dragged.x}px,${dragged.y}px) rotate(-3deg) scale(${0.9 + 0.1 * dragged.opacity})`;
  }

  function drawCaption({ caption }: FrameState) {
    const { style } = element('caption');
    style.opacity = String(caption?.opacity ?? 0);
    if (!caption) return;
    const drop = (1 - caption.opacity) * 22;
    style.transform = `translate(-50%, ${-50 + drop}%) scale(${0.96 + 0.04 * caption.opacity})`;

    // the text only changes with the caption, so it is not made again for each frame
    const key = [caption.text, ...caption.keys].join('+');
    if (key === shownCaption) return;
    shownCaption = key;
    const text = document.createElement('span');
    text.textContent = caption.text;
    const keys = caption.keys.map((name) => {
      const keyCap = document.createElement('kbd');
      keyCap.textContent = name;
      return keyCap;
    });
    element('caption').replaceChildren(text, ...keys);
  }

  // The lines of the closing card come in one after the other.
  function drawClosing({ closing }: FrameState) {
    const card = element('closing');
    card.style.opacity = String(closing);
    card.style.visibility = closing > 0 ? 'visible' : 'hidden';
    card.style.backdropFilter = `blur(${16 * closing}px)`;
    for (const [index, line] of [...card.children].entries()) {
      const progress = Math.min(1, Math.max(0, closing * 1.6 - index * 0.22));
      const { style } = line as HTMLElement;
      style.opacity = String(progress);
      style.transform = `translateY(${(1 - progress) * 18}px)`;
    }
  }
}
