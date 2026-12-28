// The story of the video: one officer sets up and uses Platform for the Robotics Club.
// Each chapter is one function. It starts on the page where the one before it stopped.

import type { Locator, Page } from 'playwright';
import { ORG } from '../fixtures/index.ts';
import type { Director } from './director.ts';

type Chapter = (director: Director) => Promise<void>;

// How long the transition of a dialog, a panel or a tab is on film.
const DIALOG_MS = 180;

const CHAPTERS: Chapter[] = [
  signIn,
  lookAtOverview,
  resolveNotification,
  setColors,
  turnOnModule,
  connectNotion,
  awardPoints,
  lookAtOrders,
  lookAtJobAlerts,
  lookAtLeetCode,
  uploadDocument,
  addAsuPages,
  testSearch,
  tuneSearch,
  schedulePod,
  deployApp,
  createToken,
  readAuditLog,
  collapseSidebar,
];

// Returns the time on the video clock at which the story ends.
export async function playStory(director: Director) {
  for (const chapter of CHAPTERS) await chapter(director);
  director.endCaption();
  return director.time;
}

async function signIn(director: Director) {
  const { page } = director;
  await page.goto('/login');
  await director.shot(0);
  director.hold(0.5);
  director.caption('Sign in with Discord');
  const discordButton = page.getByRole('link', { name: 'Continue with Discord' });
  await director.zoomTo(discordButton.locator('xpath=..'), { max: 1.75 });
  director.hold(0.2);
  await director.click(discordButton, { after: 0.1 });
  await page.waitForURL('/');
  await director.shot(0.18);

  director.caption('Pick your org');
  await director.zoomTo(page.getByRole('heading', { name: 'Choose an org' }).locator('xpath=..'));
  await director.click(page.getByRole('link', { name: /Robotics Club/ }), { after: 0.05 });
  await page.waitForURL(`/${ORG.prefix}`);
  director.zoomOut();
}

async function lookAtOverview(director: Director) {
  director.caption('See your org at a glance');
  await director.shot(0.18);
  director.hold(0.5);
  await director.glide({ x: 900, y: 330 }, { real: false });
  await director.zoomTo(card(director.page, 'Modules'), { max: 1.45, dx: 120 });
  director.hold(0.7);
  director.zoomOut();
}

async function resolveNotification(director: Director) {
  const { page } = director;
  director.caption('Resolve what needs attention');
  await openWith(director, page.getByRole('button', { name: /^Notifications/ }));
  const panel = page.getByRole('dialog', { name: 'Notifications' });
  await director.zoomTo(panel, { dx: -120 });
  await director.click(panel.getByRole('button', { name: 'Resolve', exact: true }).first(), { after: 0.6 });
  await closeDialog(director);
}

async function setColors(director: Director) {
  const { page } = director;
  await openPage(director, 'Settings', "Set your org's colors");
  await director.scrollTo('#branding', { duration: 0.6 });
  await director.zoomTo('#branding', { max: 1.55 });
  await fill(director, page.getByPlaceholder('#1f6feb'), '#2563eb', 16);
  await director.click(page.getByRole('button', { name: 'Save branding' }), { after: 0.35 });
}

async function turnOnModule(director: Director) {
  director.caption('Turn on the modules your org uses');
  director.zoomOut(0.7);
  await director.scrollTo('#modules', { duration: 0.6 });
  await director.zoomTo('#modules', { max: 1.5, dx: 260 });
  await director.click(director.page.getByRole('switch', { name: 'points', exact: true }));
  director.zoomOut();
}

async function connectNotion(director: Director) {
  const { page } = director;
  await openPage(director, 'Integrations', 'Connect Notion, Google and RunPod');
  const notion = card(page, 'Notion');
  const dialog = openDialog(page);
  await director.zoomTo(notion, { max: 1.5 });
  await openWith(director, notion.getByRole('button', { name: 'Connect' }));
  await director.zoomTo(dialog, { max: 1.5 });
  await fill(director, dialog.locator('input').first(), 'ntn_4f9a2c81b7');
  await director.click(dialog.getByRole('button', { name: 'Save' }), { animateMs: DIALOG_MS, after: 0.2 });
  await director.zoomTo(notion, { max: 1.5 });
  await director.click(notion.getByRole('button', { name: 'Test' }), { after: 0.7 });
  director.zoomOut();
}

async function awardPoints(director: Director) {
  const { page } = director;
  await openPage(director, 'Points', 'Give members points for events');
  const dialog = openDialog(page);
  await openWith(director, page.getByRole('button', { name: 'Award points' }));
  await director.zoomTo(dialog, { max: 1.55 });
  await fill(director, dialog.getByPlaceholder('ada@example.edu'), 'ada.park@example.edu', 34);
  await fill(director, dialog.getByPlaceholder('10'), '15', 22);
  await fill(director, dialog.getByPlaceholder('Build night'), 'Rover demo night');
  await director.click(dialog.getByRole('button', { name: 'Award points' }), { after: 0.1 });
  director.zoomOut();
  await openTab(director, 'Events');
  await director.zoomTo(page.locator('main table').first(), { max: 1.4 });
  director.hold(0.8);
  director.zoomOut();
}

async function lookAtOrders(director: Director) {
  await openPage(director, 'Store', 'Sell merch for points');
  director.hold(0.5);
  await openTab(director, /Orders/);
  await director.zoomTo(director.page.locator('main table').first(), { max: 1.35 });
  director.hold(0.7);
  director.zoomOut();
}

async function lookAtJobAlerts(director: Director) {
  const { page } = director;
  await openPage(director, 'Job alerts', 'Post job and hackathon alerts to Discord');
  await openWith(director, page.getByRole('button', { name: 'History of internships' }));
  await director.zoomTo(openDialog(page), { max: 1.4 });
  director.hold(0.9);
  await closeDialog(director);
}

async function lookAtLeetCode(director: Director) {
  await openPage(director, 'LeetCode', 'Post the daily LeetCode problem');
  director.hold(0.9);
}

async function uploadDocument(director: Director) {
  const { page } = director;
  const fileName = 'build-season-handbook.pdf';
  await openPage(director, 'Knowledge', 'Upload documents for your agents');
  const dialog = openDialog(page);
  await openWith(director, page.getByRole('button', { name: 'Upload', exact: true }));
  await director.zoomTo(dialog, { max: 1.4 });

  // the file comes in from the corner of the screen. Playwright cannot drag a real file, so the page gets the
  // same two events that a browser sends for one
  const dropZone = dialog.getByRole('button', { name: /Drop files here/ });
  await director.glide({ x: 1210, y: 820 }, { real: false, speed: 1.5 });
  director.startDrag(fileName);
  director.hold(0.1);
  await director.glide(dropZone, { hover: false });
  await dropZone.evaluate((element) => {
    element.dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: new DataTransfer() }));
  });
  await director.shot(0.1);
  director.hold(0.2);
  director.endDrag();
  await dropZone.evaluate((element, fileName) => {
    const dataTransfer = new DataTransfer();
    dataTransfer.items.add(new File([new Uint8Array(2_412_000)], fileName, { type: 'application/pdf' }));
    element.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer }));
  }, fileName);
  await director.shot(0.12);
  director.hold(0.25);

  await director.click(dialog.getByRole('button', { name: 'Upload', exact: true }), { after: 0.7 });
  await openWith(director, dialog.getByRole('button', { name: 'Done' }));
}

async function addAsuPages(director: Director) {
  const submodules = card(director.page, 'Source submodules');
  director.caption('Add public pages in one step');
  await director.zoomTo(submodules, { max: 1.5 });
  await director.click(submodules.getByRole('button', { name: 'Add' }), { after: 0.8 });
}

async function testSearch(director: Director) {
  const { page } = director;
  const search = card(page, 'Test search');
  director.caption('Test what your agents will find');
  director.zoomOut(0.7);
  await director.scrollTo(search, { margin: 40 });
  await director.zoomTo(search, { max: 1.5 });
  await fill(director, page.getByLabel('Search query'), 'When is the next build night?');
  await director.click(page.getByRole('button', { name: 'Search', exact: true }), { after: 0.1 });
  await director.scrollTo(search, { margin: 40, duration: 0.5 });
  await director.zoomTo(search, { max: 1.45 });
  director.hold(1.0);
}

async function tuneSearch(director: Director) {
  const { page } = director;
  director.caption('Tune how search ranks passages');
  director.zoomOut(0.7);
  await director.scrollToOffset(0, { duration: 0.6 });
  await openWith(director, page.getByRole('button', { name: 'Search settings' }));
  await director.zoomTo(openDialog(page), { max: 1.3 });
  director.hold(0.9);
  await closeDialog(director);
}

async function schedulePod(director: Director) {
  const { page } = director;
  await openPage(director, 'Godfather', 'Schedule GPU pods for workshops');
  const dialog = openDialog(page);
  await openWith(director, page.getByRole('button', { name: 'Sessions of Workshop GPU (A40)' }));
  await director.zoomTo(dialog, { max: 1.45 });
  await fill(director, dialog.getByPlaceholder('Intro to PyTorch'), 'Robot arm workshop');
  await director.click(dialog.getByRole('button', { name: 'Add session' }), { after: 0.7 });
  await closeDialog(director);
}

async function deployApp(director: Director) {
  const { page } = director;
  await openPage(director, 'Apps', "Deploy your org's apps");
  const dialog = openDialog(page);
  await openWith(
    director,
    page.getByRole('button', { name: 'rover-telemetry' }).or(page.getByText('rover-telemetry', { exact: true })).first(),
  );
  await director.zoomTo(dialog, { max: 1.3, dy: -120 });
  await director.click(dialog.getByRole('button', { name: 'Deploy', exact: true }), { after: 0.05 });
  await director.click(dialog.getByPlaceholder('v1.2.0'), { after: 0.05, hover: false });
  await director.type('v1.9.0', { keysPerSecond: 20 });
  await director.click(dialog.getByRole('button', { name: 'Preview' }), { after: 0.45 });
  await director.click(dialog.getByRole('button', { name: 'Deploy v1.9.0' }), { after: 0.7 });
  await closeDialog(director);
}

async function createToken(director: Director) {
  const { page } = director;
  await openPage(director, 'Connections', 'Give a service a scoped token');
  await director.click(page.getByRole('button', { name: 'New token' }), { after: 0.05 });
  await director.zoomTo(card(page, 'New service token'), { max: 1.45 });
  await fill(director, page.getByPlaceholder('sparky-engine'), 'events-bot', 26);
  await director.click(page.getByLabel('knowledge:read'), { after: 0.05 });
  await director.click(page.getByLabel('calendar:read'), { after: 0.1 });
  await director.click(page.getByRole('button', { name: 'Create token' }), { after: 0.1 });
  await director.zoomTo(card(page, 'Token created'));
  director.hold(0.9);
  director.zoomOut();
}

async function readAuditLog(director: Director) {
  const { page } = director;
  await openPage(director, 'Activity', 'Every change goes in the audit log');
  await director.zoomTo(page.locator('main').first(), { max: 1.3, dy: -160 });
  director.hold(0.8);
  await director.click(page.getByRole('tab', { name: 'Knowledge runs' }), { animateMs: DIALOG_MS, after: 0.6 });
  director.zoomOut();
  await director.glide({ x: 760, y: 420 }, { real: false });
}

async function collapseSidebar(director: Director) {
  director.caption('Collapse the sidebar', ['Ctrl', 'B']);
  director.hold(0.3);
  await director.press('Control+b', { animateMs: 220, after: 0.2 });
  await director.click(pageLink(director.page, 'Overview'), { after: 0.2 });
  director.hold(0.9);
}

// Opens a page from the sidebar.
async function openPage(director: Director, label: string, caption: string) {
  await director.click(pageLink(director.page, label), { after: 0.1 });
  director.caption(caption);
}

async function openTab(director: Director, name: string | RegExp) {
  await director.click(director.page.getByRole('tab', { name }), { animateMs: DIALOG_MS, after: 0.1 });
}

// Clicks a button that opens or closes a dialog, and films the dialog while it moves.
async function openWith(director: Director, button: Locator) {
  await director.click(button, { animateMs: DIALOG_MS, after: 0.05 });
}

async function closeDialog(director: Director) {
  director.zoomOut();
  await director.press('Escape', { animateMs: DIALOG_MS, after: 0.05 });
}

async function fill(director: Director, field: Locator, text: string, keysPerSecond = 30) {
  await director.click(field, { after: 0.05 });
  await director.type(text, { keysPerSecond });
}

const pageLink = (page: Page, label: string) =>
  page.getByRole('navigation', { name: 'Pages' }).getByRole('link', { name: label, exact: true });

const openDialog = (page: Page) => page.locator('dialog[open]');

const card = (page: Page, heading: string) =>
  page.getByRole('heading', { name: heading }).locator('xpath=ancestor::div[contains(@class,"rounded")][1]');
