// The API of the video: the fixtures, plus the state changes that the story makes, such as a module that turns on
// or a new token. The state lives in the fixture bodies, so the page that reads one later sees the change.

import type { Route } from 'playwright';
import { answerFrom, isApiCall, type Responses } from '../browser.ts';
import { type Branding, BRANDING, fixtures, ORG, type PodSession, type Source } from '../fixtures/index.ts';
import { clock, HOUR, MINUTE } from '../fixtures/time.ts';

type DemoData = ReturnType<typeof fixtures>;

// The JSON bodies that the dashboard sends to the routes that the story calls.
interface RequestBody {
  modules?: Record<string, boolean>;
  logo_url?: string;
  accent_color?: string;
  website_url?: string;
  user_identifier?: string;
  points?: number;
  event?: string;
  ids?: string[];
  fields?: Record<string, string>;
  title?: string | null;
  start_at?: string;
  stop_at?: string;
  dry_run?: boolean;
  tag?: string;
  name?: string;
  kind?: string;
  scopes?: string[];
}

interface Answer {
  status?: number;
  json?: unknown;
  redirect?: string;
}

// The match has the parts of the path that the pattern puts in brackets.
type Handler = (data: DemoData, body: RequestBody, match: RegExpMatchArray) => Answer;

const DASHBOARD = `/api/dashboard/${ORG.prefix}` as const;
const ORGANIZATION = `/api/organizations/${ORG.id}` as const;
const POINTS = `/api/points/${ORG.prefix}` as const;
const PODS = `/api/compute/${ORG.prefix}/pods` as const;
const DEMO_APP = `${DASHBOARD}/apps/rover-telemetry` as const;

const OFFICER_ID = '1290000000000000101';
const UPLOADED_FILE = 'build-season-handbook.pdf';

// The routes that change something or need more than a fixture. All other GET requests are answered from the
// fixtures, and a request that changes something and is not here gets an empty 200.
const HANDLERS: [method: string, path: string, handle: Handler][] = [
  ['GET', '/api/auth/login', () => ({ redirect: '/auth?code=demo' })],
  ['POST', '/api/auth/exchange', () => ({ json: { access_token: 'demo-access', refresh_token: 'demo-refresh' } })],
  ['PUT', `${ORGANIZATION}/modules`, saveModules],
  ['POST', `${ORGANIZATION}/tokens`, createToken],
  ['PUT', `${DASHBOARD}/branding`, saveBranding],
  ['POST', `${POINTS}/assign_points`, awardPoints],
  ['POST', `${DASHBOARD}/knowledge/documents`, uploadDocument],
  ['POST', `${DASHBOARD}/knowledge/submodules/asu/sync`, syncAsuPages],
  ['POST', `${DASHBOARD}/knowledge/search`, (data) => ({ json: data[`${DASHBOARD}/knowledge/search`] })],
  ['POST', `${DASHBOARD}/notifications/resolve`, resolveNotifications],
  ['PUT', `${DASHBOARD}/integrations/([a-z]+)`, saveIntegration],
  ['POST', `${DASHBOARD}/integrations/([a-z]+)/test`, () => ({ json: { ok: true, message: 'Connected as Robotics Club Bot.' } })],
  ['POST', `${PODS}/([^/]+)/sessions`, addSession],
  ['POST', `${DEMO_APP}/deploy`, deployApp],
];

// The time of a change is the time of the request, not of the start of the recording.
const at = (offset = 0) => clock(Date.now())(offset);

// Returns the function that answers each API call of the dashboard.
export function demoApi(baseUrl: string) {
  const data = buildDemoData();
  return (route: Route) => {
    if (!isApiCall(route, baseUrl)) return route.fallback();
    const request = route.request();
    const { pathname } = new URL(request.url());
    for (const [method, path, handle] of HANDLERS) {
      const match = request.method() === method && pathname.match(new RegExp(`^${path}$`));
      if (match) return sendAnswer(route, baseUrl, handle(data, readBody(route), match));
    }
    if (request.method() !== 'GET') return route.fulfill({ status: 200, json: {} });
    return answerFrom(route, data);
  };
}

function sendAnswer(route: Route, baseUrl: string, { status = 200, json, redirect }: Answer) {
  if (redirect) return route.fulfill({ status: 302, headers: { location: `${baseUrl}${redirect}` } });
  return route.fulfill({ status, json });
}

// An upload is not JSON, so it has no body that a handler can use.
function readBody(route: Route): RequestBody {
  try {
    return route.request().postDataJSON() ?? {};
  } catch {
    return {};
  }
}

// The fixtures as they are when the story starts.
function buildDemoData(): DemoData {
  const data = fixtures();
  const overview = data[`${DASHBOARD}/overview`];

  // The org starts with points off and no accent color. The story turns both on.
  const modules = data[`${ORGANIZATION}/modules`].modules.map((module) => ({ ...module, enabled: module.enabled && module.name !== 'points' }));
  data[`${ORGANIZATION}/modules`] = { modules };
  overview.modules = modules;
  const branding: Branding = { ...BRANDING, accent_color: null };
  data[`${DASHBOARD}/branding`] = branding;
  overview.organization.branding = branding;

  // The officer of the story has the officer role in three orgs and is not the superadmin.
  data['/api/organizations/'] = [
    ORG,
    { id: 2, name: 'Data Science Club', prefix: 'datasci', guild_id: '1290000000000000300', icon_url: null },
    { id: 3, name: 'Game Dev Guild', prefix: 'gamedev', guild_id: '1290000000000000400', icon_url: null },
  ];
  data['/api/superadmin/check'] = { is_superadmin: false };

  return Object.assign(data, { [`/api/feeds/${ORG.prefix}/feeds/internships/history`]: buildFeedHistory() });
}

function buildFeedHistory() {
  const run = (offset: number, duration_ms: number, found: number, posted: number) => ({
    started_at: at(offset),
    duration_ms,
    found,
    new: posted,
    posted,
    recorded: false,
    error: null,
  });
  const item = (title: string, offset: number) => ({ title, posted: true, created_at: at(offset) });
  return {
    runs: [
      run(-4 * MINUTE, 1800, 412, 3),
      run(-3 * HOUR, 1600, 409, 2),
      run(-6 * HOUR, 2100, 407, 0),
      run(-9 * HOUR, 1700, 407, 4),
    ],
    items: [
      item('Robotics Software Intern - Northwind Robotics', -4 * MINUTE),
      item('Embedded Systems Intern - Example Aerospace', -4 * MINUTE),
      item('Computer Vision Intern - Contoso Labs', -4 * MINUTE),
      item('Firmware Engineering Intern - Fabrikam Motors', -3 * HOUR),
    ],
  };
}

// Adds the change to the audit log, so the Activity page at the end of the video lists what the story did.
let nextAuditId = 300;
function recordChange(data: DemoData, action: string, status = 200) {
  const entry = {
    id: nextAuditId++,
    created_at: at(),
    source: 'http',
    action,
    org: ORG.prefix,
    actor_kind: 'officer',
    actor_id: OFFICER_ID,
    status,
    details: null,
  };
  data[`${ORGANIZATION}/audit`].entries.unshift(entry);
  data[`${DASHBOARD}/overview`].activity.unshift(entry);
}

function saveModules(data: DemoData, body: RequestBody): Answer {
  const { modules } = data[`${ORGANIZATION}/modules`];
  for (const module of modules) module.enabled = body.modules?.[module.name] ?? module.enabled;
  recordChange(data, 'PUT /api/organizations/<int:org_id>/modules');
  return { json: { modules } };
}

function createToken(data: DemoData, body: RequestBody): Answer {
  data[`${ORGANIZATION}/tokens`].tokens.unshift({
    id: 15,
    name: body.name ?? '',
    kind: body.kind ?? '',
    scopes: body.scopes ?? [],
    display: 'plat_7Qm2',
    created_by: 'officer',
    created_at: at(),
    expires_at: null,
    last_used_at: null,
  });
  recordChange(data, 'POST /api/organizations/<int:org_id>/tokens', 201);
  return { status: 201, json: { token: 'plat_7Qm2hX9cLw4pT1vZ8nBy3KdR6sFj0aEu' } };
}

function saveBranding(data: DemoData, body: RequestBody): Answer {
  const branding = data[`${DASHBOARD}/branding`];
  branding.logo_url = body.logo_url || null;
  branding.accent_color = body.accent_color || null;
  branding.website_url = body.website_url || null;
  recordChange(data, 'PUT /api/dashboard/<prefix>/branding');
  return { json: branding };
}

function awardPoints(data: DemoData, body: RequestBody): Answer {
  const { users } = data[`${POINTS}/users`];
  const member = users.find((user) => user.email === body.user_identifier || user.username === body.user_identifier);
  if (!member) return { status: 404, json: { error: 'No member with that email or username' } };

  const points = body.points ?? 0;
  member.points += points;
  const entries = data[`${POINTS}/get_points`];
  entries.push({
    id: entries.length + 1,
    points,
    event: body.event ?? '',
    awarded_by_officer: 'officer',
    timestamp: at(),
    last_updated: at(),
    user_id: member.id,
    organization_id: ORG.id,
  });
  recordChange(data, 'POST /api/points/<prefix>/assign_points', 201);
  return { status: 201, json: { message: 'Points awarded' } };
}

function uploadDocument(data: DemoData): Answer {
  const key = `upload/${UPLOADED_FILE}`;
  const { sources } = data[`${DASHBOARD}/knowledge/sources`];
  const { runs } = data[`${DASHBOARD}/knowledge/runs`];
  sources.unshift(buildUploadedSource(key, sources.length));
  runs.unshift({ id: 10, source_key: key, kind: 'upload', started_at: at(), duration_ms: 2600, changed: true, chunks: 48, error: null });
  recordChange(data, 'POST /api/dashboard/<prefix>/knowledge/documents', 201);
  const file = { file: UPLOADED_FILE, key, changed: true, chunks: 48, error: null };
  return { status: 201, json: { indexed: 1, unchanged: 0, failed: 0, files: [file] } };
}

const buildUploadedSource = (key: string, index: number): Source => ({
  id: `00000000-0000-4000-8000-0000000001${String(index).padStart(2, '0')}`,
  key,
  url: null,
  title: UPLOADED_FILE,
  category: 'documents',
  public: false,
  version_id: null,
  content_hash: null,
  embedding_model: 'nomic-embed-text-v1.5',
  chunk_count: 48,
  fetched_at: at(),
  updated_at: at(),
  crawl: null,
});

function syncAsuPages(data: DemoData): Answer {
  const [asu] = data[`${DASHBOARD}/knowledge/submodules`].submodules;
  asu.sources = 46;
  recordChange(data, 'POST /api/dashboard/<prefix>/knowledge/submodules/<name>/sync');
  return { json: { added: 46, updated: 0, retired: 0 } };
}

function resolveNotifications(data: DemoData, body: RequestBody): Answer {
  const ids = body.ids ?? [];
  const feed = data[`${DASHBOARD}/notifications`];
  for (const notification of feed.notifications) {
    if (!ids.includes(notification.id)) continue;
    notification.resolved_at = at();
    notification.resolved_by = OFFICER_ID;
  }
  feed.open = feed.notifications.filter((notification) => !notification.resolved_at).length;
  const overview = data[`${DASHBOARD}/overview`];
  overview.problems = overview.problems.filter((problem) => !ids.includes(problem.id));
  recordChange(data, 'POST /api/dashboard/<prefix>/notifications/resolve');
  return { json: feed };
}

function saveIntegration(data: DemoData, body: RequestBody, [, key]: RegExpMatchArray): Answer {
  const list = data[`${DASHBOARD}/integrations`];
  const integration = list.integrations.find((integration) => integration.key === key);
  if (integration) {
    for (const field of integration.fields) {
      if (body.fields?.[field.name]) Object.assign(field, { set: true, updated_at: at() });
    }
    integration.source = 'org';
  }
  recordChange(data, 'PUT /api/dashboard/<prefix>/integrations/<key>');
  return { json: list };
}

function addSession(data: DemoData, body: RequestBody, [path, podId]: RegExpMatchArray): Answer {
  const { sessions } = (data as Responses)[path] as { sessions: PodSession[] };
  const scheduled = {
    pod_id: podId,
    title: body.title ?? null,
    start_at: body.start_at ?? '',
    stop_at: body.stop_at ?? '',
  };
  const session: PodSession = { ...scheduled, id: 50 + sessions.length, started: false, finished: false, created_by: OFFICER_ID };
  sessions.push(session);
  sessions.sort((first, second) => first.start_at.localeCompare(second.start_at));
  data[`${DASHBOARD}/overview`].sections.godfather.sessions.push(scheduled);
  recordChange(data, 'POST /api/compute/<prefix>/pods/<pod_id>/sessions', 201);
  return { status: 201, json: { session } };
}

function deployApp(data: DemoData, body: RequestBody): Answer {
  if (body.dry_run) return { json: data[`${DEMO_APP}/deploy`] };
  const deployment = {
    id: 53,
    tag: body.tag ?? '',
    status: 'deploying',
    actor: `officer:${OFFICER_ID}`,
    error: null,
    manifest_ref: '9f3c2a1',
    started_at: at(),
    finished_at: null,
  };
  const app = data[DEMO_APP];
  app.deployments.unshift(deployment);
  app.latest_deployment = deployment;
  recordChange(data, 'POST /api/dashboard/<prefix>/apps/<name>/deploy', 202);
  return { status: 202, json: { deployment } };
}
