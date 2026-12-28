// The superadmin space: every org, the Discord servers, the server itself and its services.
import { audit, buildActivity } from './activity.ts';
import { buildOrgErrors } from './errors.ts';
import { buildOrgLimits } from './limits.ts';
import { buildOrgDetail, buildOtherOrgs, type Org, ORG } from './org.ts';
import { buildMembers } from './points.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

// A container or process on the server, as the services route lists it.
type ServiceRow = [
  name: string,
  kind: string,
  used: number | null,
  limit: number | null,
  ports: number[],
  domains: string[],
  owner: string | null,
  org: Org | null,
  set: boolean,
];

const GB = 1024 ** 3;

export function superadminRoutes(at: At) {
  const org = buildOrgDetail(at);
  const orgs = [org, ...buildOtherOrgs(at)];
  return {
    '/api/superadmin/check': { is_superadmin: true },
    '/api/superadmin/orgs': {
      orgs: orgs.map((org, index) => ({
        id: org.id,
        name: org.name,
        prefix: org.prefix,
        guild_id: org.guild_id,
        icon_url: org.icon_url,
        is_active: org.is_active,
        officer_role_id: org.officer_role_id,
        created_at: at(-(120 - index * 20) * DAY),
        members: [buildMembers(at).length, 64, 23, 9][index] ?? 0,
        modules_on: ['knowledge', 'points', 'points.store', 'calendar', 'godfather', 'hosting', 'feeds'].slice(0, [7, 4, 3, 2][index] ?? 0),
        near: buildOrgLimits(at).find((limit) => limit.org.id === org.id)?.near ?? [],
        open_errors: index === 0 ? buildOrgErrors(at).length : 0,
        last_activity: at(-[5, 25, 240, 30 * 24 * 60][index] * MINUTE),
      })),
    },
    '/api/superadmin/dashboard': {
      available_guilds: [
        { id: '1290000000000000600', name: 'Hackathon Team', icon: { url: null } },
        { id: '1290000000000000700', name: 'Photography Club', icon: { url: null } },
      ],
      existing_orgs: orgs,
      officer_orgs: [org],
    },
    [`/api/superadmin/guild_roles/${ORG.guild_id}` as const]: {
      roles: [
        role('1290000000000000200', 'Admin', 5),
        role('1290000000000000201', 'Officer', 4),
        role('1290000000000000202', 'Project lead', 3),
        role('1290000000000000203', 'Member', 1),
      ],
    },
    '/api/superadmin/audit': { entries: buildAudit(at) },
    '/api/superadmin/submodules': {
      submodules: [
        { key: 'knowledge.asu', title: 'Arizona State University', origin: 'code', status: 'shared', subscribers: 3, sources: 42, passages: 18_240, failing: [{ key: 'asu/catalog/fall', error: 'HTTP 503 from catalog.apps.asu.edu' }] },
        { key: 'feeds.jobs', title: 'Job alerts', origin: 'code', status: 'shared', subscribers: 2, sources: 0, passages: 0, failing: [] },
        { key: 'feeds.hackathons', title: 'Hackathons', origin: 'code', status: 'shared', subscribers: 1, sources: 0, passages: 0, failing: [] },
        { key: 'robotics-pack', title: 'Robotics build guides', origin: 'org', status: 'draft', subscribers: 0, sources: 6, passages: 410, failing: [] },
      ],
    },
    '/api/superadmin/publishers': { publishers: [{ org_id: org.id, prefix: org.prefix, source: 'superadmin' }] },
    '/api/superadmin/server': {
      cpus: 2,
      load: [0.42, 0.37, 0.31],
      uptime_seconds: 41 * 24 * 3600,
      memory: { total: 7.75 * GB, available: 4.9 * GB },
      disk: { total: 96 * GB, used: 48 * GB, free: 48 * GB },
      database_bytes: 1.1 * 1024 ** 2,
      database: 'postgresql',
      container: { memory_used: 0.29 * GB, memory_limit: 1.5 * GB, cpu_limit: 1.5, process_uptime_seconds: 5 * 3600 + 12 * 60 },
      bot_ready: true,
      jobs: { backend: 'procrastinate', queue: { todo: 2, doing: 1 } },
    },
    '/api/superadmin/server/services': { agent: { age_seconds: 12, stale: false }, services: buildServices(org) },
    '/api/superadmin/server/services/crm_server/logs': {
      logs: '2026-10-12T01:20:11Z Nest application successfully started\n2026-10-12T01:20:12Z Listening on port 3000\n2026-10-12T01:31:40Z GET /healthz 200 4ms\n',
    },
  };
}

// The latest changes in every org and on the server.
function buildAudit(at: At) {
  const { activity, jobs } = buildActivity(at);
  return [
    audit(at, 402, -5 * MINUTE, 'PUT /api/superadmin/update_officer_role/<int:org_id>', { org: null }),
    audit(at, 401, -25 * MINUTE, 'PUT /api/organizations/<int:org_id>/settings', { org: 'datasci' }),
    ...activity.slice(0, 3),
    audit(at, 204, -4 * HOUR, 'POST /api/points/<prefix>/import', { org: 'gamedev', status: 201 }),
    ...jobs.slice(0, 2),
  ].sort((first, second) => second.created_at.localeCompare(first.created_at));
}

function buildServices(org: Org) {
  return (
    [
      ['platform-api', 'container', 0.23 * GB, 1.5 * GB, [8000], ['api.example.org'], 'platform', null, false],
      ['platform-dashboard', 'container', 0.02 * GB, 0.25 * GB, [5001], ['admin.example.org'], 'platform', null, false],
      ['proxy', 'container', 0.1 * GB, null, [81], ['proxy.example.org'], 'infrastructure', null, true],
      ['vaultwarden', 'container', 0.04 * GB, null, [8081], ['vault.example.org'], 'platform', null, true],
      ['crm_server', 'container', 0.49 * GB, null, [2020], ['crm.robotics.example.org'], 'org', org, true],
      ['website', 'process', 0.08 * GB, null, [3002], ['robotics.example.org'], null, null, false],
      ['old-site', 'container', null, null, [], [], null, null, false],
    ] satisfies ServiceRow[]
  ).map(([name, kind, used, limit, ports, domains, owner, org, set]) => ({
    name,
    kind,
    state: used == null ? 'created' : 'running',
    status: used == null ? 'Created' : 'Up 2 weeks',
    image: null,
    project: null,
    memory_used: used,
    memory_limit: limit,
    cpu_percent: used == null ? null : 0.4,
    ports,
    domains,
    owner,
    org: org ? { id: org.id, name: org.name, prefix: org.prefix } : null,
    set,
  }));
}

const role = (id: string, name: string, position: number) => ({ id, name, color: 0, position, permissions: '0' });
