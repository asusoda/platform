// The modules of the org: their switches, the Explore catalog and the shared sub-modules.
import { ORG } from './org.ts';
import { type At, MINUTE } from './time.ts';

export interface ModuleState {
  name: string;
  description: string;
  enabled: boolean;
  parent?: string;
  shared?: boolean;
}

interface Need {
  key: string;
  label: string;
  kind: string;
  optional: boolean;
  connected: boolean;
}

interface ModuleLimit {
  key: string;
  label: string;
  window: string | null;
  paid_by: string;
}

interface Submodule {
  name: string;
  key: string;
  title: string;
  description: string;
}

export const MODULES: ModuleState[] = [
  { name: 'points', description: 'Points, leaderboards and event check-ins', enabled: true },
  { name: 'calendar', description: 'Notion to Google Calendar sync and the public events feed', enabled: true },
  { name: 'godfather', description: "GPU and CPU pods on the org's RunPod account that members SSH into", enabled: true },
  { name: 'feeds', description: 'New job listings and hackathons posted to an alert destination', enabled: true },
  { name: 'uptime', description: 'Checks of sites and Hosting apps, with an event when one goes down or up', enabled: true },
  { name: 'knowledge', description: 'Pages and documents that agents search', enabled: true },
  { name: 'integrations', description: 'Tools of the services the org connects, for agents', enabled: true },
  { name: 'hosting', description: 'Apps the org deploys to a hosting provider', enabled: true },
  { name: 'bot.leetcode', description: 'Posts the daily LeetCode question in a Discord channel and checks who solved it.', enabled: true, parent: 'bot', shared: false },
  { name: 'bot.games', description: "Jeopardy games in the org's Discord server.", enabled: true, parent: 'bot', shared: false },
  { name: 'points.leaderboard', description: 'Members ranked by points, for officers, the public page and agents.', enabled: true, parent: 'points', shared: false },
  { name: 'points.checkins', description: 'Gives event points to each member on an attendance CSV.', enabled: true, parent: 'points', shared: false },
  { name: 'points.store', description: 'A merch store that members pay for with points.', enabled: true, parent: 'points', shared: false },
  { name: 'knowledge.asu', description: 'Public ASU pages and live queries: library hours, events, courses, dining, scholarships, news, shuttles, jobs, sports.', enabled: true, parent: 'knowledge', shared: true },
  { name: 'knowledge.web', description: "Search the web through Google, Brave and Bing with the org's SearXNG, or the deployment's.", enabled: true, parent: 'knowledge', shared: false },
  { name: 'knowledge.asu_signin', description: "An officer's ASU sign-in, so agents can read clubs and events on Sun Devil Central.", enabled: true, parent: 'knowledge', shared: false },
  { name: 'feeds.jobs', description: 'New software internship and new grad roles from GitHub job lists.', enabled: true, parent: 'feeds', shared: true },
  { name: 'feeds.hackathons', description: 'Upcoming hackathons from Hack Club, Euro-Hackathons and Hackalist.', enabled: false, parent: 'feeds', shared: true },
];

// The title of each sub-module switch
const SUBMODULE_TITLES: Record<string, string> = {
  'points.leaderboard': 'Leaderboard',
  'points.checkins': 'Check-ins',
  'points.store': 'Store',
  'knowledge.asu': 'Arizona State University',
  'knowledge.web': 'Web search',
  'knowledge.asu_signin': 'ASU sign-in',
  'feeds.jobs': 'Job alerts',
  'feeds.hackathons': 'Hackathons',
};

const need = (key: string, label: string, connected: boolean, extra: Partial<Need> = {}): Need => ({
  key,
  label,
  kind: 'integration',
  optional: false,
  connected,
  ...extra,
});

// The modules on the Explore page. enabled comes from MODULES.
const CATALOG = [
  { name: 'points', title: 'Points', description: "Points, leaderboards and event check-ins.", category: 'Members', switchable: true, needs: [], submodules: ['points.leaderboard', 'points.checkins', 'points.store'], shared_content: [] },
  { name: 'knowledge', title: 'Knowledge', description: "Pages and documents that agents search, with crawls on a schedule.", category: 'AI', switchable: true, needs: [need('embeddings', 'Embeddings service', true, { optional: true }), need('firecrawl', 'Firecrawl', false, { optional: true }), need('searxng', 'Web search (SearXNG)', true, { optional: true })], submodules: ['knowledge.asu', 'knowledge.web', 'knowledge.asu_signin'], shared_content: ['asu'] },
  { name: 'integrations', title: 'Integration tools', description: "Gives agents the tools of the services that the org connects.", category: 'AI', switchable: true, needs: [], submodules: [], shared_content: [] },
  { name: 'feeds', title: 'Feeds', description: 'Posts new internship and new grad roles from GitHub job lists, and upcoming hackathons, to Discord channels.', category: 'Automations', switchable: true, needs: [], submodules: ['feeds.jobs', 'feeds.hackathons'], shared_content: ['jobs', 'hackathons'] },
  { name: 'calendar', title: 'Calendar sync', description: "Copies Notion events to Google Calendar and the public events feed.", category: 'Automations', switchable: true, needs: [need('notion', 'Notion', false), need('google', 'Google service account', true)], submodules: [], shared_content: [] },
  { name: 'uptime', title: 'Uptime', description: "Checks the org's sites and Hosting apps, with an event when one goes down or comes back.", category: 'Automations', switchable: true, needs: [], submodules: [], shared_content: [] },
  { name: 'bot.leetcode', title: 'LeetCode', description: "Posts the daily LeetCode question in a Discord channel and checks who solved it.", category: 'Discord', parent: 'bot', switchable: true, needs: [need('discord', 'Discord bot', true)], submodules: [], shared_content: [] },
  { name: 'bot.games', title: 'Games', description: "Jeopardy games in the org's Discord server.", category: 'Discord', parent: 'bot', switchable: true, needs: [need('discord', 'Discord bot', true)], submodules: [], shared_content: [] },
  { name: 'godfather', title: 'Godfather', description: "GPU and CPU pods that members connect to with the Godfather CLI.", category: 'Compute', switchable: true, needs: [need('runpod', 'RunPod', true)], submodules: [], shared_content: [] },
];
const LAYERS = [
  { name: 'hosting', title: 'Hosting', description: "Deploys the org's apps to a hosting provider, and rolls back to an earlier tag.", category: null, switchable: true, needs: [need('runpod', 'RunPod', true), need('github', 'GitHub', true, { optional: true })], submodules: [], shared_content: [] },
];
const CATEGORIES = ['Members', 'AI', 'Automations', 'Discord', 'Compute'];
const SUBMODULES: Record<string, Submodule> = {
  asu: { name: 'asu', key: 'knowledge.asu', title: 'Arizona State University', description: 'Public ASU pages and live queries: library hours, events, courses, dining, scholarships, news, shuttles, jobs, sports.' },
  jobs: { name: 'jobs', key: 'feeds.jobs', title: 'Job alerts', description: 'New software internship and new grad roles from GitHub job lists.' },
  hackathons: { name: 'hackathons', key: 'feeds.hackathons', title: 'Hackathons', description: 'Upcoming hackathons from Hack Club, Euro-Hackathons and Hackalist.' },
};

// The limits each module's use counts against (core/limits.py)
const MODULE_LIMITS: Record<string, ModuleLimit[]> = {
  knowledge: [
    { key: 'knowledge.sources', label: 'Sources', window: null, paid_by: 'org' },
    { key: 'knowledge.passages', label: 'Passages', window: null, paid_by: 'org' },
    { key: 'knowledge.embeddings_per_day', label: 'Texts embedded a day (knowledge and agent memory)', window: 'day', paid_by: 'metered' },
  ],
  godfather: [{ key: 'godfather.pods', label: 'Pods', window: null, paid_by: 'org' }],
  hosting: [{ key: 'runpod.apps', label: 'Hosting apps', window: null, paid_by: 'org' }],
  uptime: [{ key: 'uptime.monitors', label: 'Uptime monitors', window: null, paid_by: 'org' }],
  alerts: [{ key: 'alerts.destinations', label: 'Alert destinations', window: null, paid_by: 'org' }],
};

export function moduleRoutes(at: At) {
  const submodules = buildSharedSubmodules(at);
  return {
    [`/api/dashboard/${ORG.prefix}/modules` as const]: moduleCatalog(),
    [`/api/organizations/${ORG.id}/modules` as const]: { modules: MODULES },
    [`/api/dashboard/${ORG.prefix}/submodules` as const]: { submodules },
    [`/api/dashboard/${ORG.prefix}/knowledge/submodules` as const]: { submodules },
  };
}

// The body of GET /api/dashboard/<org>/modules for the given switch states.
export function moduleCatalog(states: ModuleState[] = MODULES) {
  const enabled = Object.fromEntries(states.map((state) => [state.name, state.enabled]));
  const card = (module: (typeof CATALOG)[number] | (typeof LAYERS)[number]) => ({
    ...module,
    parent: 'parent' in module ? module.parent : null,
    enabled: enabled[module.name] ?? true,
    ready: module.needs.every((need) => need.connected || need.optional),
    submodules: module.submodules.map((key) => {
      const state = states.find((state) => state.name === key);
      return { key, title: SUBMODULE_TITLES[key] ?? key, description: state?.description ?? '', shared: state?.shared ?? false, enabled: state?.enabled ?? true };
    }),
    shared_content: module.shared_content.map((key) => SUBMODULES[key]),
    limits: MODULE_LIMITS[module.name] ?? [],
  });
  return { categories: CATEGORIES, modules: CATALOG.map(card), layers: LAYERS.map(card) };
}

// The titles of the modules that need each integration.
const UNLOCKS = CATALOG.flatMap((module) => module.needs.filter((need) => need.kind === 'integration').map((need) => [need.key, module.title]));
export const unlocks = (key: string) => UNLOCKS.filter(([integration]) => integration === key).map(([, title]) => title).sort();

// ASU has three orgs. This org uses ASU and the job alerts, not the hackathons.
function buildSharedSubmodules(at: At) {
  return [
    {
      name: 'asu',
      key: 'knowledge.asu',
      title: 'Arizona State University',
      description: 'Public ASU pages and live queries: library hours, events, courses, dining, scholarships, news, shuttles, jobs, sports.',
      key_prefix: 'asu/',
      pages: 226,
      queries: ['courses', 'course_catalog', 'scholarships', 'events', 'news', 'dining', 'web'],
      feeds: [],
      parts: [
        { kind: 'pages', count: 226, paid_by: 'shared', module: 'knowledge' },
        { kind: 'queries', count: 7, paid_by: 'org', module: 'knowledge' },
      ],
      sources: 226,
      last_crawl: at(-40 * MINUTE),
      subscribed: true,
      subscribers: 3,
      modules: ['knowledge'],
    },
    {
      name: 'jobs',
      key: 'feeds.jobs',
      title: 'Job alerts',
      description: 'New software internship and new grad roles from GitHub job lists.',
      key_prefix: null,
      pages: 0,
      queries: [],
      feeds: ['internships', 'new-grad'],
      parts: [{ kind: 'feeds', count: 2, paid_by: 'org', module: 'feeds' }],
      sources: 0,
      last_crawl: null,
      subscribed: true,
      subscribers: 2,
      modules: ['feeds'],
    },
    {
      name: 'hackathons',
      key: 'feeds.hackathons',
      title: 'Hackathons',
      description: 'Upcoming hackathons from Hack Club, Euro-Hackathons and Hackalist.',
      key_prefix: null,
      pages: 0,
      queries: [],
      feeds: ['hackathons'],
      parts: [{ kind: 'feeds', count: 1, paid_by: 'org', module: 'feeds' }],
      sources: 0,
      last_crawl: null,
      subscribed: false,
      subscribers: 1,
      modules: ['feeds'],
    },
  ];
}
