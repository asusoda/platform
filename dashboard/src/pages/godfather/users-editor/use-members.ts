// What the editor reads from the API: the roles and members of the Discord server, and the names of listed ids.
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../../../lib/api';
import { godfatherPath } from '../shared';

export type ServerMember = { id: string; name: string; username?: string | null; avatar?: string | null };
type MemberPage = { members: ServerMember[]; total: number };
type Role = { id: string; name: string; color: string };

const PAGE_SIZE = 100;
// The most ids a pod lists; the same limit as MAX_ALLOWED_USERS in modules/godfather/pod_spec.py.
export const MAX_USERS = 500;

export function useRoles(prefix: string) {
  return useQuery({
    queryKey: ['godfather', prefix, 'member-roles'],
    queryFn: () => api<{ roles: Role[] }>(`/api/users/${prefix}/discord/roles`).then((body) => body.roles),
    enabled: Boolean(prefix),
    staleTime: 300_000,
    retry: false,
  });
}

// The first members whose name starts with search and who have the role.
export function useMemberPage(prefix: string, search: string, role: string) {
  return useQuery({
    queryKey: ['godfather', prefix, 'members', search, role],
    queryFn: () => fetchMembers(prefix, search, role, PAGE_SIZE),
    enabled: Boolean(prefix),
    staleTime: 60_000,
    retry: false,
    placeholderData: keepPreviousData,
  });
}

// Every member of the same filter at once, for "Add all".
export function useAllMembers(prefix: string, search: string, role: string, onLoaded: (members: ServerMember[]) => void) {
  return useMutation({
    mutationFn: () => fetchMembers(prefix, search, role, MAX_USERS),
    onSuccess: (page) => onLoaded(page.members),
  });
}

// the pod only saves ids, and nobody can read 18 digits. so for everyone we dont have a name for yet, ask for the
// names in one go.
export function useMemberNames(prefix: string, ids: string[]) {
  return useQuery({
    queryKey: ['godfather', prefix, 'member-names', ids.join(',')],
    queryFn: () => api<{ members: ServerMember[] }>(`${membersPath(prefix)}?ids=${ids.join(',')}`).then((body) => namesById(body.members)),
    enabled: Boolean(prefix) && ids.length > 0,
    staleTime: 300_000,
    retry: false,
  });
}

export function namesById(members: ServerMember[]): Record<string, string> {
  return Object.fromEntries(members.map((member) => [member.id, member.name]));
}

function membersPath(prefix: string): string {
  return `${godfatherPath(prefix)}/members`;
}

function fetchMembers(prefix: string, search: string, role: string, limit: number): Promise<MemberPage> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (search) params.set('q', search);
  if (role) params.set('role', role);
  return api<MemberPage>(`${membersPath(prefix)}?${params}`);
}
