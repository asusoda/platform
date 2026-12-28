// The limits of each org, with what each org uses.
import { buildOrgDetail, buildOtherOrgs, ORG } from './org.ts';
import { type At, DAY } from './time.ts';

// A per-org limit: key, module, label, unit, window, default and the use of each of the three orgs.
type LimitSpec = [
  key: string,
  module: string,
  label: string,
  unit: string,
  window: string | null,
  value: number,
  used: number[],
];

// A limit counts as near from this share on.
const NEAR = 0.8;

// Per-org limits (core/limits.py): [key, module, label, unit, window, default, used by each org]
const LIMIT_SPECS: LimitSpec[] = [
  ['alerts.destinations', 'alerts', 'Alert destinations', 'destinations', null, 20, [5, 0, 1]],
  ['godfather.pods', 'godfather', 'Pods', 'pods', null, 10, [4, 9, 0]],
  ['knowledge.embeddings_per_day', 'knowledge', 'Texts embedded a day (knowledge and agent memory)', 'texts', 'day', 500000, [12840, 431200, 0]],
  ['knowledge.jobs_per_day', 'knowledge', 'Crawls, re-indexes and re-embeds started by hand a day', 'jobs', 'day', 200, [6, 41, 0]],
  ['knowledge.passages', 'knowledge', 'Passages', 'passages', null, 250000, [18420, 236900, 0]],
  ['knowledge.sources', 'knowledge', 'Sources', 'sources', null, 1000, [212, 880, 0]],
  ['knowledge.uploads_per_day', 'knowledge', 'Files uploaded a day', 'files', 'day', 500, [4, 12, 0]],
  ['mcp.calls_per_minute', 'mcp', 'Tool calls a minute (MCP and /api/tools)', 'calls', 'minute', 300, [18, 120, 2]],
  ['runpod.apps', 'hosting', 'Hosting apps', 'apps', null, 25, [5, 2, 0]],
  ['uptime.monitors', 'uptime', 'Uptime monitors', 'monitors', null, 50, [8, 3, 0]],
];

const LIMIT_CATALOG = LIMIT_SPECS.map(([key, module, label, unit, window, value]) => ({
  key,
  module,
  label,
  unit,
  window,
  default: value,
  paid_by: window ? 'metered' : 'org',
  integrations: key === 'knowledge.embeddings_per_day' ? ['embeddings'] : [],
}));

// What the superadmin set for each org, and the modules that are off there. Both are in the order of the orgs.
const OVERRIDES: Record<string, number | null>[] = [
  { 'godfather.pods': 12 },
  { 'knowledge.sources': 1200, 'mcp.calls_per_minute': null },
  {},
];
const MODULES_OFF: Set<string>[] = [new Set(), new Set(['hosting']), new Set(['knowledge', 'godfather', 'hosting'])];

export function limitRoutes(at: At) {
  const orgLimits = buildOrgLimits(at);
  return {
    [`/api/organizations/${ORG.id}/limits` as const]: { limits: orgLimits[0].limits.filter((limit) => limit.enabled) },
    '/api/superadmin/limits': { catalog: LIMIT_CATALOG, near: NEAR, orgs: orgLimits },
  };
}

export function buildOrgLimits(at: At) {
  const orgs = [buildOrgDetail(at), ...buildOtherOrgs(at).slice(0, 2)];
  return orgs.map((org, index) => {
    const limits = buildLimitRows(index);
    const near = limits.filter((limit) => limit.enabled && limit.value !== null && limit.used >= NEAR * Math.max(limit.value, 1)).map((limit) => limit.key);
    const overrides = Object.entries(OVERRIDES[index]).map(([key, value]) => ({ key, value, updated_at: at(-3 * DAY), updated_by: 'superadmin:1290000000000000999' }));
    return { org: { id: org.id, name: org.name, prefix: org.prefix, is_active: true }, limits, near, overrides };
  });
}

const buildLimitRows = (orgIndex: number) =>
  LIMIT_SPECS.map(([key, module, , , , value, used], index) => {
    const override = key in OVERRIDES[orgIndex];
    return { ...LIMIT_CATALOG[index], value: override ? OVERRIDES[orgIndex][key] : value, override, used: used[orgIndex], enabled: !MODULES_OFF[orgIndex].has(module) };
  });
