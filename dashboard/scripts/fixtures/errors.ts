// Open errors of the org and of the server.
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

export function errorRoutes(at: At) {
  const orgErrors = buildOrgErrors(at);
  const serverErrors = [
    errorGroup(at, 22, 'worker', null, 'OperationalError', 'job failed name=knowledge.crawl_due: database is locked', 'core/jobs.py:_execute', null, 26, -2 * DAY, -9 * DAY),
  ];
  return {
    [`/api/dashboard/${ORG.prefix}/errors` as const]: { errors: orgErrors, open: orgErrors.length, events: orgErrors.reduce((sum, entry) => sum + entry.count, 0), webhook_set: true },
    '/api/superadmin/errors': { errors: [...orgErrors, ...serverErrors].sort((first, second) => second.last_seen.localeCompare(first.last_seen)) },
  };
}

export function buildOrgErrors(at: At) {
  return [
    errorGroup(at, 41, 'api', ORG.prefix, 'ReadTimeout', 'Exception on /api/compute/robotics/pods [POST]: Read timed out. (read timeout=30)', 'core/hosting/runpod.py:create_pod', '/api/compute/<string:org_prefix>/pods', 7, -18 * MINUTE, -2 * DAY, POD_STACK, {
      request: 'POST /api/compute/robotics/pods',
      logger: 'flask.app',
      line: 'modules/godfather/api.py:88',
      release: '2710b68c4f1e',
      host: 'soda-internal-api',
      pid: 7,
      thread: 'ThreadPoolExecutor-0_3',
      python: '3.12.7',
    }),
    errorGroup(at, 39, 'browser', ORG.prefix, 'ApiError', 'Could not reach the API. It may be restarting or have stopped mid-request.', '/robotics/hosting (mutation)', '/robotics/hosting (mutation)', 4, -26 * MINUTE, -1 * DAY),
    errorGroup(at, 35, 'api', ORG.prefix, 'KeyError', "Error in sync_members: 'guild_id'", 'modules/members/service.py:sync_discord_members', '/api/users/<string:org_prefix>/discord/sync', 3, -3 * HOUR, -3 * HOUR),
    errorGroup(at, 30, 'bot', ORG.prefix, 'HTTPException', '403 Forbidden (error code: 50013): Missing Permissions', 'modules/bot/submodules/leetcode/service.py:post_daily', null, 2, -9 * HOUR, -2 * DAY),
  ];
}

const errorGroup = (
  at: At,
  id: number,
  source: string,
  org: string | null,
  kind: string,
  message: string,
  location: string,
  route: string | null,
  count: number,
  lastOffset: number,
  firstOffset: number,
  stack: string | null = null,
  context: Record<string, string | number> = {},
) => ({
  id,
  source,
  org,
  kind,
  message,
  location,
  route,
  stack,
  count,
  first_seen: at(firstOffset),
  last_seen: at(lastOffset),
  resolved_at: null,
  resolved_by: null,
  context,
});

const POD_STACK = [
  'Traceback (most recent call last):',
  '  File "modules/godfather/api.py", line 88, in create_pod',
  '    return service.create_pod(db, org, body, actor)',
  '  File "modules/godfather/service.py", line 214, in create_pod',
  '    pod = runpod.create_pod(key, spec)',
  '  File "core/hosting/runpod.py", line 61, in create_pod',
  '    response = requests.post(url, json=spec, timeout=30)',
  '  File "/app/.venv/lib/python3.12/site-packages/requests/api.py", line 115, in post',
  '    return request("post", url, data=data, json=json, **kwargs)',
  '  File "/app/.venv/lib/python3.12/site-packages/requests/adapters.py", line 713, in send',
  '    raise ReadTimeout(e, request=request)',
  'requests.exceptions.ReadTimeout: HTTPSConnectionPool(host=\'rest.runpod.io\', port=443): Read timed out. (read timeout=30)',
].join('\n');
