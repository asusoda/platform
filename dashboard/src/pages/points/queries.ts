// The Points requests: members, entries, CSV imports, and the changes an officer makes to them.
import { type QueryClient, queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { PointEntry, PointsHistory, PointsImport, PointsMember } from '../../lib/types';

// Points that an agent, the bot or a CSV import adds show within this time. An unchanged list answers 304.
export const POINTS_REFETCH_MS = 15_000;
// How often an import that runs asks for its progress.
const IMPORT_POLL_MS = 2_000;

export type MembersBody = { total_users: number; users: PointsMember[] };

const pointsPath = (prefix: string) => `/api/points/${prefix}`;
const memberPath = (prefix: string, key: string) => `${pointsPath(prefix)}/users/${encodeURIComponent(key)}`;

// The email of a member, or the uuid of one without an email.
export const memberKey = (member: { email: string | null; uuid?: string }) => member.email ?? member.uuid ?? '';

const pointsMembersQuery = (prefix: string) =>
  queryOptions({
    queryKey: ['points', prefix, 'members'],
    queryFn: () => api<MembersBody>(`${pointsPath(prefix)}/users`),
    enabled: Boolean(prefix),
    refetchInterval: POINTS_REFETCH_MS,
  });

const pointsEntriesQuery = (prefix: string) =>
  queryOptions({
    queryKey: ['points', prefix, 'entries'],
    queryFn: () => api<PointEntry[]>(`${pointsPath(prefix)}/get_points`),
    enabled: Boolean(prefix),
    refetchInterval: POINTS_REFETCH_MS,
  });

export const usePointsMembers = (prefix: string) => useQuery(pointsMembersQuery(prefix));
export const usePointsEntries = (prefix: string) => useQuery(pointsEntriesQuery(prefix));

// Starts both Points requests, for a sidebar hover or before the module check of the page answers.
export function prefetchPoints(client: QueryClient, prefix: string) {
  void client.prefetchQuery(pointsMembersQuery(prefix));
  void client.prefetchQuery(pointsEntriesQuery(prefix));
}

// The entries of one member. key is empty while no member is open.
export function useMemberHistory(prefix: string, key: string) {
  return useQuery({
    queryKey: ['points', prefix, 'history', key],
    queryFn: () => api<PointsHistory>(`${memberPath(prefix, key)}/points`),
    enabled: Boolean(key),
    refetchInterval: POINTS_REFETCH_MS,
  });
}

// True while an import run is queued or running.
export const isImportRunning = (run: PointsImport | undefined) => run?.status === 'queued' || run?.status === 'running';

// the interval is a function here, so it can turn itself off: still running -> 2 seconds, done -> false.
// One CSV import run. It asks again every IMPORT_POLL_MS until the run is done or failed.
export function usePointsImport(prefix: string, id: number | null) {
  return useQuery({
    queryKey: ['points', prefix, 'imports', id],
    queryFn: () => api<PointsImport>(`${pointsPath(prefix)}/imports/${id}`),
    enabled: Boolean(prefix) && id !== null,
    refetchInterval: (query) => (!query.state.data || isImportRunning(query.state.data) ? IMPORT_POLL_MS : false),
  });
}

// The newest CSV import runs. It asks again while one runs.
export function usePointsImports(prefix: string) {
  return useQuery({
    queryKey: ['points', prefix, 'imports'],
    queryFn: () => api<{ imports: PointsImport[] }>(`${pointsPath(prefix)}/imports`),
    enabled: Boolean(prefix),
    refetchInterval: (query) => (query.state.data?.imports.some(isImportRunning) ? IMPORT_POLL_MS : POINTS_REFETCH_MS),
  });
}

export type Upload = { file: File; event: string; points: string };

export function useUploadCheckIns(prefix: string, onStarted: (importId: number) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ file, event, points }: Upload) => {
      const body = new FormData();
      body.append('file', file);
      body.append('event_name', event);
      body.append('event_points', points);
      return api<{ message: string; import_id: number }>(`${pointsPath(prefix)}/uploadEventCSV`, { method: 'POST', body });
    },
    onSuccess: ({ import_id }) => {
      onStarted(import_id);
      void client.invalidateQueries({ queryKey: ['points', prefix, 'imports'], exact: true });
    },
  });
}

export type Award = { member: string; points: number; event: string | null; awardedBy: string | null };

// A Discord user ID: the add_points route finds members by it.
const DISCORD_ID = /^[0-9]{15,25}$/;

export function useAwardPoints(prefix: string, onAwarded: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ member, points, event, awardedBy }: Award) => {
      const body = { points, event, awarded_by_officer: awardedBy };
      return DISCORD_ID.test(member)
        ? send(`${pointsPath(prefix)}/add_points`, 'POST', { ...body, user_discord_id: member })
        : send(`${pointsPath(prefix)}/assign_points`, 'POST', { ...body, user_identifier: member });
    },
    onSuccess: (_, { member, points }) => {
      if (!DISCORD_ID.test(member)) addToTotals(client, prefix, [member], points);
      refreshPoints(client, prefix);
      onAwarded();
    },
  });
}

export type MemberFields = Record<string, string | null>;

// member is null for a new one, and then the fields have the email.
export function useSaveMember(prefix: string, member: PointsMember | null, onSaved: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (fields: MemberFields) =>
      member ? send(memberPath(prefix, memberKey(member)), 'PUT', fields) : send(`${pointsPath(prefix)}/users`, 'POST', fields),
    onSuccess: () => {
      refreshPoints(client, prefix);
      onSaved();
    },
  });
}

export function useDeleteEntry(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => send(`${pointsPath(prefix)}/entries/${id}`, 'DELETE'),
    onSuccess: () => refreshPoints(client, prefix),
  });
}

// The route deletes one entry for each call: the first entry of that member for that event. So there is one email
// for each entry, and the same email can be in the list twice.
export function useDeleteEventEntries(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ event, emails }: { event: string; emails: string[] }) => {
      for (const email of emails) await send(`${pointsPath(prefix)}/delete_points`, 'DELETE', { user_email: email, event });
    },
    onSettled: () => refreshPoints(client, prefix),
  });
}

// Loads again every page that shows a points total: Points, Overview, Store and the member store.
export function refreshPoints(client: QueryClient, prefix: string) {
  for (const area of ['points', 'overview', 'store', 'member-store']) void client.invalidateQueries({ queryKey: [area, prefix] });
}

// so you click "award" and the number moves right away. the real answer comes a moment later and replaces our
// guess.
// Adds points to the members in the cached list at once, so a total moves before the refetch answers.
export function addToTotals(client: QueryClient, prefix: string, keys: string[], points: number) {
  const wanted = new Set(keys.map((key) => key.toLowerCase()));
  const isWanted = (user: PointsMember) => [user.email, user.username, user.uuid].some((key) => key && wanted.has(key.toLowerCase()));
  client.setQueryData<MembersBody>(
    ['points', prefix, 'members'],
    (body) => body && { ...body, users: body.users.map((user) => (isWanted(user) ? { ...user, points: user.points + points } : user)) },
  );
}
