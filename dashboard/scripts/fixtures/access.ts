// Who may do what: tokens with their scopes, tool groups and secrets.
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

interface Token {
  id: number;
  name: string;
  kind: string;
  scopes: string[];
  limits?: Record<string, Record<string, string[]>>;
  display: string;
  created_by: string;
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
}

const SCOPES = {
  'knowledge:read': "Search the organization's knowledge and public sources",
  'knowledge:write': "Write and delete the organization's knowledge sources",
  'calendar:read': "Read the org's upcoming events",
  'points:read': "Read the org's points leaderboard (names and totals, no emails or student IDs)",
  'apps:read': 'List apps on RunPod, their pods and deployments',
  'apps:deploy': 'Deploy a new image tag of an app',
  'apps:manage': 'Register app manifests and roll apps back',
  'godfather:manage': "List the org's Godfather pods and start, stop, restart or terminate them",
  'org:read': "Read the org's name, description and enabled modules",
  'members:read': "Read the org's members with emails, student IDs, profile fields and points history",
  'points:write': 'Award points, delete point entries and import event attendance CSVs',
  'tokens:manage': 'List, make and revoke machine tokens. A token made with a tool gets only scopes that the calling token has',
  'github:read': "Read the org's GitHub repos, issues, pull requests and Actions runs",
  'github:write': 'Create and change issues, pull requests, comments and files on GitHub (with confirm)',
  'google:read': "Read the org's Google Calendar events, Drive files and Sheets",
  'google:write': 'Create Calendar events and add rows to Sheets (with confirm)',
  'gmail:read': 'Search and read the mail of the Workspace user that Google acts as',
  'gmail:send': 'Send mail as the Workspace user that Google acts as (with confirm)',
  'notion:read': 'Search and read the Notion pages and databases shared with the org\'s integration',
  'notion:write': 'Create Notion pages and database rows (with confirm)',
  'runpod:read': "Read the org's RunPod pods, endpoints, templates, volumes and billing",
  'runpod:write': 'Create, change, start, stop and delete pods and endpoints on RunPod (with confirm)',
  'web:read': "Search the web through the org's SearXNG",
};

// The scopes that no integration owns, in the groups that the API sends
const SCOPE_GROUPS = [
  { title: 'Org', scopes: ['org:read'] },
  { title: 'Members', scopes: ['members:read', 'points:read', 'points:write'] },
  { title: 'Content', scopes: ['calendar:read', 'knowledge:read', 'knowledge:write'] },
  { title: 'Hosting', scopes: ['apps:read', 'apps:deploy', 'apps:manage', 'godfather:manage'] },
  { title: 'Access and keys', scopes: ['tokens:manage'] },
];
const ADMIN_SCOPES = ['tokens:manage'];

// The tool groups of the org, as GET /api/dashboard/<org>/tool-groups gives them
const toolGroup = (layer: 'base' | 'service' | 'module') => ([key, tools]: [string, number | null]) => ({ key, layer, tools });
const TOOL_GROUPS = {
  allowed: ['access', 'activity', 'calendar', 'github', 'knowledge', 'org', 'search'],
  groups: [
    ...(
      [['access', 10], ['activity', 11], ['connections', 4], ['discord', 6], ['hosting', 16], ['members', 5], ['modules', 4], ['org', 8], ['search', 1], ['server', 7]] as [string, number][]
    ).map(toolGroup('base')),
    ...([['github', null], ['google', 10], ['notion', 4], ['runpod', null]] as [string, number | null][]).map(toolGroup('service')),
    ...(
      [['calendar', 5], ['feeds', 6], ['godfather', 17], ['knowledge', 17], ['leetcode', 2], ['points', 6], ['store', 6], ['uptime', 6]] as [string, number][]
    ).map(toolGroup('module')),
  ],
};
const SCOPE_PRESETS = [
  { key: 'read', label: 'Read only', scopes: Object.keys(SCOPES).filter((scope) => scope.endsWith(':read')).sort() },
  { key: 'write', label: 'Read and write', scopes: Object.keys(SCOPES).filter((scope) => !ADMIN_SCOPES.includes(scope)).sort() },
  { key: 'all', label: 'All', scopes: Object.keys(SCOPES).sort() },
];

const GOOGLE_TOOLS = {
  'google:read': ['google.calendar_events', 'google.calendar_list', 'google.drive_read', 'google.drive_search', 'google.sheets_read'],
  'google:write': ['google.calendar_create_event', 'google.sheets_append'],
  'gmail:read': ['google.gmail_read', 'google.gmail_search'],
  'gmail:send': ['google.gmail_send'],
};

// The services a token can reach, with the scopes that open each.
const INTEGRATIONS = [
  { key: 'discord', title: 'Discord', connected: true, scopes: [], through: [], limits: [], used_by: ['bot', 'feeds', 'users'] },
  {
    key: 'embeddings',
    title: 'Embeddings',
    connected: true,
    scopes: [],
    through: ['knowledge:read', 'knowledge:write'],
    limits: [],
    used_by: ['knowledge'],
  },
  { key: 'firecrawl', title: 'Firecrawl', connected: false, scopes: [], through: ['knowledge:write'], limits: [], used_by: ['knowledge'] },
  {
    key: 'github',
    title: 'GitHub',
    connected: true,
    scopes: ['github:read', 'github:write'],
    through: ['apps:manage'],
    limits: ['repos', 'tools'],
    tools: {},
    remote: true,
  },
  {
    key: 'google',
    title: 'Google',
    connected: true,
    scopes: ['gmail:read', 'gmail:send', 'google:read', 'google:write'],
    through: [],
    limits: [],
    tools: GOOGLE_TOOLS,
  },
  {
    key: 'notion',
    title: 'Notion',
    connected: true,
    scopes: ['notion:read', 'notion:write'],
    through: ['calendar:read'],
    limits: [],
    tools: { 'notion:read': ['notion.query_database', 'notion.read_page', 'notion.search'], 'notion:write': ['notion.create_page'] },
  },
  { key: 'openrouter', title: 'OpenRouter', connected: true, scopes: [], through: [], limits: [], used_by: ['knowledge'] },
  {
    key: 'runpod',
    title: 'RunPod',
    connected: true,
    scopes: ['runpod:read', 'runpod:write'],
    through: ['apps:deploy', 'apps:manage', 'apps:read', 'godfather:manage'],
    limits: [],
    tools: {},
    remote: true,
  },
  {
    key: 'searxng',
    title: 'Web search (SearXNG)',
    connected: false,
    scopes: ['web:read'],
    through: ['knowledge:read'],
    limits: [],
    tools: { 'web:read': ['knowledge.web_search'] },
  },
];

const SCOPE_USES = {
  'knowledge:read': ['embeddings', 'searxng'],
  'knowledge:write': ['embeddings', 'firecrawl'],
  'calendar:read': ['notion'],
  'apps:read': ['runpod'],
  'apps:manage': ['runpod', 'github'],
  'apps:deploy': ['runpod'],
  'godfather:manage': ['runpod'],
};

export function accessRoutes(at: At) {
  return {
    [`/api/organizations/${ORG.id}/tokens` as const]: {
      tokens: buildTokens(at),
      scopes: SCOPES,
      integrations: INTEGRATIONS,
      uses: SCOPE_USES,
      groups: SCOPE_GROUPS,
      admin: ADMIN_SCOPES,
      presets: SCOPE_PRESETS,
    },
    [`/api/dashboard/${ORG.prefix}/tool-groups` as const]: TOOL_GROUPS,
    [`/api/organizations/${ORG.id}/secrets` as const]: {
      configured: true,
      secrets: [
        secret(at, 'github_token', "GitHub token that can read the contents of the org's private app repos", -8 * DAY),
        secret(at, 'google_service_account', "Google service account key (JSON) that owns this org's calendar", -30 * DAY),
        secret(at, 'notion_api_key', "Notion integration token for this org's events database", -30 * DAY),
        secret(at, 'runpod_api_key', "RunPod API key the org's apps are deployed and billed with", -45 * DAY),
      ],
    },
  };
}

export function buildTokens(at: At): Token[] {
  return [
    {
      id: 11,
      name: 'Claude',
      kind: 'oauth',
      scopes: ['knowledge:read', 'calendar:read', 'github:read'],
      limits: { github: { repos: ['my-org/*'] } },
      display: 'plat_4hQ2',
      created_by: 'officer',
      created_at: at(-40 * DAY),
      expires_at: null,
      last_used_at: at(-3 * MINUTE),
    },
    {
      id: 12,
      name: 'rover-deploy',
      kind: 'app',
      scopes: ['apps:read', 'apps:deploy'],
      display: 'plat_9xLm',
      created_by: 'officer',
      created_at: at(-25 * DAY),
      expires_at: null,
      last_used_at: at(-5 * HOUR),
    },
    {
      id: 13,
      name: 'Cursor',
      kind: 'oauth',
      scopes: ['knowledge:read', 'points:read'],
      display: 'plat_Tb7c',
      created_by: 'officer',
      created_at: at(-12 * DAY),
      expires_at: null,
      last_used_at: at(-26 * HOUR),
    },
    {
      id: 14,
      name: 'docs-sync',
      kind: 'app',
      scopes: ['knowledge:write'],
      display: 'plat_e2Rw',
      created_by: 'officer',
      created_at: at(-60 * DAY),
      expires_at: null,
      last_used_at: at(-2 * DAY),
    },
  ];
}

const secret = (at: At, name: string, description: string, setOffset: number | null) => ({
  name,
  description,
  set: setOffset !== null,
  updated_at: setOffset === null ? null : at(setOffset),
  updated_by: setOffset === null ? null : '1290000000000000101',
});
