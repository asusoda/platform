// The fictional org, and the other orgs of the deployment.
import { type At, DAY, HOUR } from './time.ts';

export interface Org {
  id: number;
  name: string;
  prefix: string;
  guild_id: string;
  icon_url: string | null;
}

export interface Branding {
  logo_url: string | null;
  accent_color: string | null;
  website_url: string | null;
}

export interface OrgDetail extends Org {
  description: string | null;
  is_active: boolean;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  officer_role_id: string | null;
  google_calendar_id: string | null;
  notion_database_id: string | null;
  calendar_sync_enabled: boolean;
  last_sync_at: string | null;
}

// The literal types of id and prefix give the routes in fixtures() their exact paths as keys.
export const ORG = {
  id: 1,
  name: 'Robotics Club',
  prefix: 'robotics',
  guild_id: '1290000000000000000',
  icon_url: null,
} as const satisfies Org;

export const BRANDING: Branding = { logo_url: null, accent_color: '#2563eb', website_url: 'https://robotics.example.org' };

export function orgRoutes(at: At) {
  const orgs: Org[] = [ORG];
  return {
    '/api/organizations/': orgs,
    [`/api/organizations/${ORG.id}` as const]: buildOrgDetail(at),
    [`/api/dashboard/${ORG.prefix}/branding` as const]: BRANDING,
  };
}

export function buildOrgDetail(at: At): OrgDetail {
  return detail(at, ORG, {
    description: 'Builds rovers, drones and competition robots. Weekly build nights and workshops.',
    officer_role_id: '1290000000000000201',
    google_calendar_id: 'robotics-events@group.calendar.google.com',
    notion_database_id: '9f3c2a1b7d5e4c8a9b0e1f2a3b4c5d6e',
    last_sync_at: at(-2 * HOUR),
  });
}

export function buildOtherOrgs(at: At): OrgDetail[] {
  return [
    detail(
      at,
      { id: 2, name: 'Data Science Club', prefix: 'datasci', guild_id: '1290000000000000300', icon_url: null },
      { officer_role_id: '1290000000000000301' },
    ),
    detail(at, { id: 3, name: 'Game Dev Guild', prefix: 'gamedev', guild_id: '1290000000000000400', icon_url: null }),
    detail(
      at,
      { id: 4, name: 'Chess Society', prefix: 'chess', guild_id: '1290000000000000500', icon_url: null },
      { is_active: false, officer_role_id: '1290000000000000501' },
    ),
  ];
}

const detail = (at: At, org: Org, rest: Partial<OrgDetail> = {}): OrgDetail => ({
  description: null,
  is_active: true,
  config: {},
  created_at: at(-200 * DAY),
  updated_at: at(-3 * DAY),
  officer_role_id: null,
  google_calendar_id: null,
  notion_database_id: null,
  calendar_sync_enabled: false,
  last_sync_at: null,
  ...org,
  ...rest,
});
