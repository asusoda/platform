// API responses for a fictional org, used by screenshots.ts, perf.ts and demo-video/. Every name, id and token
// here is made up. Each file next to this one has the responses of one part of the API.
import { accessRoutes } from './access.ts';
import { activityRoutes } from './activity.ts';
import { alertRoutes } from './alerts.ts';
import { calendarRoutes } from './calendar.ts';
import { errorRoutes } from './errors.ts';
import { feedRoutes } from './feeds.ts';
import { godfatherRoutes } from './godfather.ts';
import { hostingRoutes } from './hosting.ts';
import { integrationRoutes } from './integrations.ts';
import { knowledgeRoutes } from './knowledge.ts';
import { limitRoutes } from './limits.ts';
import { moduleRoutes } from './modules.ts';
import { ORG, orgRoutes } from './org.ts';
import { overviewRoutes } from './overview.ts';
import { pointRoutes } from './points.ts';
import { storeRoutes } from './store.ts';
import { superadminRoutes } from './superadmin.ts';
import { clock } from './time.ts';
import { uptimeRoutes } from './uptime.ts';

export type { PodSession } from './godfather.ts';
export type { Source } from './knowledge.ts';
export { type Branding, BRANDING, ORG } from './org.ts';

// The body of each path. The paths are literal types, so a path that has no body is a type error.
export function fixtures(now: number = Date.now()) {
  const at = clock(now);
  return {
    ...orgRoutes(at),
    ...overviewRoutes(at),
    ...moduleRoutes(at),
    ...integrationRoutes(at),
    ...accessRoutes(at),
    ...limitRoutes(at),
    ...activityRoutes(at),
    ...errorRoutes(at),
    ...alertRoutes(at),
    ...pointRoutes(at),
    ...storeRoutes(at),
    ...knowledgeRoutes(at),
    ...feedRoutes(at),
    ...calendarRoutes(at),
    ...uptimeRoutes(at),
    ...godfatherRoutes(at),
    ...hostingRoutes(at),
    ...superadminRoutes(at),
  };
}

// The ASU sign-in while Duo shows a code, for the asu-duo screenshot.
export function asuDuoFixtures(now: number = Date.now()) {
  const data = fixtures(now);
  const path = `/api/dashboard/${ORG.prefix}/submodules/asu/signin` as const;
  const asu = {
    ...data[path],
    attempt: {
      state: 'duo_code',
      message: 'Enter the code 482916 in the Duo app.',
      code: '482916',
      reason: null,
      started_at: clock(now)(-20_000),
      finished_at: null,
    },
  };
  return { ...data, [path]: asu };
}
