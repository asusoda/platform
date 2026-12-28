// The members of the org and their points: totals, the entries behind them, and CSV imports.
import { buildOrgDetail, ORG } from './org.ts';
import { type At, DAY, MINUTE } from './time.ts';

interface PointEntry {
  id: number;
  points: number;
  event: string;
  awarded_by_officer: string;
  timestamp: string;
  last_updated: string;
  user_id: number;
  organization_id: number;
}

const FIRST_MEMBER_ID = 100;

// The members, by name, email and whether their Discord account is linked. Other lists name a member by the place here.
export const PEOPLE: [name: string, email: string, linked: boolean][] = [
  ['Ada Park', 'ada.park@example.edu', true],
  ['Bruno Silva', 'bruno.silva@example.edu', true],
  ['Chen Wei', 'chen.wei@example.edu', true],
  ['Dana Ortiz', 'dana.ortiz@example.edu', false],
  ['Eli Novak', 'eli.novak@example.edu', true],
  ['Farah Haddad', 'farah.haddad@example.edu', true],
  ['Gus Moreno', 'gus.moreno@example.edu', false],
  ['Hana Sato', 'hana.sato@example.edu', true],
];

// Who got points for which event.
const AWARDS: [event: string, points: number, offset: number, who: number[]][] = [
  ['Build night', 10, -2 * DAY, [0, 1, 2, 4, 5, 7]],
  ['Robot demo day', 25, -9 * DAY, [0, 2, 3, 5]],
  ['Intro to ROS workshop', 15, -16 * DAY, [0, 1, 4, 6, 7]],
  ['Soldering workshop', 10, -23 * DAY, [1, 2, 3]],
  ['Regional competition', 50, -40 * DAY, [0, 2, 5]],
];

export const memberId = (place: number) => FIRST_MEMBER_ID + place;

export function pointRoutes(at: At) {
  const members = buildMembers(at);
  const imports = buildImports(at);
  return {
    [`/api/points/${ORG.prefix}/users` as const]: {
      organization: { name: ORG.name, prefix: ORG.prefix, description: buildOrgDetail(at).description },
      total_users: members.length,
      users: members,
    },
    [`/api/points/${ORG.prefix}/get_points` as const]: buildEntries(at),
    ...buildHistories(at),
    [`/api/points/${ORG.prefix}/imports` as const]: { imports },
    [`/api/points/${ORG.prefix}/imports/8` as const]: imports[1],
    [`/api/users/${ORG.prefix}/discord/sync` as const]: { matched: 214, new_users: 171, joined: 188, already: 26 },
    [`/api/users/${ORG.prefix}/discord/roles` as const]: {
      roles: [
        { id: '1200', name: 'Officers', color: '#e67e22' },
        { id: '1201', name: 'GPU workshop', color: '#3498db' },
        { id: '1202', name: 'Members', color: '#2ecc71' },
      ],
    },
  };
}

export function buildMembers(at: At) {
  const entries = buildEntries(at);
  return PEOPLE.map(([name, email, linked], index) => ({
    id: memberId(index),
    uuid: `5b1f0c2e-0000-4000-8000-00000000010${index}`,
    name,
    username: email.split('@')[0],
    email,
    major: null,
    discord_linked: linked,
    points: entries.filter((entry) => entry.user_id === memberId(index)).reduce((sum, entry) => sum + entry.points, 0),
    joined_at: at(-(60 + index * 7) * DAY),
    created_at: at(-(60 + index * 7) * DAY),
  }));
}

function buildEntries(at: At): PointEntry[] {
  const entries: PointEntry[] = [];
  for (const [event, points, offset, places] of AWARDS) {
    for (const place of places) {
      entries.push({
        id: entries.length + 1,
        points,
        event,
        awarded_by_officer: event === 'Robot demo day' ? 'CSV Upload' : 'officer',
        timestamp: at(offset + place * MINUTE),
        last_updated: at(offset + place * MINUTE),
        user_id: memberId(place),
        organization_id: ORG.id,
      });
    }
  }
  entries.push({
    id: entries.length + 1,
    points: -40,
    event: 'Storefront Purchase - Order #41',
    awarded_by_officer: 'System',
    timestamp: at(-5 * DAY),
    last_updated: at(-5 * DAY),
    user_id: memberId(0),
    organization_id: ORG.id,
  });
  return entries;
}

// The points history route of each member.
function buildHistories(at: At) {
  const entries = buildEntries(at);
  return Object.fromEntries(
    buildMembers(at).map((member) => [
      `/api/points/${ORG.prefix}/users/${encodeURIComponent(member.email)}/points`,
      {
        user: { id: member.id, name: member.name, email: member.email, username: member.username },
        organization: { name: ORG.name, prefix: ORG.prefix },
        total_points: member.points,
        points_history: entries
          .filter((entry) => entry.user_id === member.id)
          .sort((first, second) => second.timestamp.localeCompare(first.timestamp))
          .map(({ id, points, event, awarded_by_officer, timestamp, last_updated }) => ({
            id,
            points,
            event,
            awarded_by_officer,
            timestamp,
            last_updated,
          })),
      },
    ]),
  );
}

// CSV import runs: one that runs, and one that ended with two failed rows.
function buildImports(at: At) {
  return [
    { id: 9, event: 'Build night', points: 10, status: 'running', rows_total: 300, rows_done: 125, awarded: 118, skipped: 4, errors: [], created_by: 'officer', created_at: at(-2 * MINUTE), finished_at: null },
    {
      id: 8,
      event: 'Robot demo day',
      points: 25,
      status: 'done',
      rows_total: 42,
      rows_done: 42,
      awarded: 38,
      skipped: 2,
      errors: [
        { row: 17, email: null, message: 'The row has no email or no name' },
        { row: 31, email: 'sam@example', message: 'Could not add the member: Invalid email' },
      ],
      created_by: 'officer',
      created_at: at(-9 * DAY),
      finished_at: at(-9 * DAY + MINUTE),
    },
  ];
}
