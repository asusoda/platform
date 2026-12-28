// The orgs of the deployment, and what the superadmin changes on them.
import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import { isBotDown } from '../../lib/queries';
import type { AvailableGuild, GuildRole, SuperadminDashboard, SuperadminOrg } from '../../lib/types';

const ORGS_KEY = ['superadmin-orgs'];
const GUILDS_KEY = ['superadmin-dashboard'];
const MAX_RETRIES = 2;
const BOT_DOWN = 'The Discord bot is not available, so servers and roles cannot be read. Check that the bot process is running, then try again.';

// Every org, from the database. It needs no bot.
export function useAdminOrgs() {
  return useQuery({ queryKey: ORGS_KEY, queryFn: () => api<{ orgs: SuperadminOrg[] }>('/api/superadmin/orgs').then((body) => body.orgs) });
}

// The Discord servers with no org, from the bot. A bot that is down stays down for a while, so no retry then.
export function useAvailableGuilds() {
  return useQuery({
    queryKey: GUILDS_KEY,
    queryFn: () => api<SuperadminDashboard>('/api/superadmin/dashboard'),
    retry: (failures, error) => !isBotDown(error) && failures < MAX_RETRIES,
  });
}

export function useGuildRoles(guildId: string) {
  return useQuery({
    queryKey: ['guild-roles', guildId],
    queryFn: () => api<{ roles: GuildRole[] }>(`/api/superadmin/guild_roles/${guildId}`),
    retry: false,
  });
}

export function useAddOrg(guild: AvailableGuild, onAdded: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send(`/api/superadmin/add_org/${guild.id}`, 'POST'),
    onSuccess: () => {
      refreshOrgLists(client);
      onAdded();
    },
  });
}

export function useSaveOfficerRole(org: SuperadminOrg, onSaved: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (roleId: string) => send(`/api/superadmin/update_officer_role/${org.id}`, 'PUT', { officer_role_id: roleId }),
    onSuccess: () => {
      refreshOrg(client, org);
      onSaved();
    },
  });
}

export function useRemoveOrg(org: SuperadminOrg, onRemoved: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send(`/api/superadmin/remove_org/${org.id}`, 'DELETE'),
    onSuccess: () => {
      refreshOrg(client, org);
      onRemoved();
    },
  });
}

// The error to show. A 503 of the bot says what to check.
export const explainError = (error: unknown) => (isBotDown(error) ? BOT_DOWN : error);

function refreshOrgLists(client: QueryClient) {
  client.invalidateQueries({ queryKey: ORGS_KEY });
  client.invalidateQueries({ queryKey: GUILDS_KEY });
  client.invalidateQueries({ queryKey: ['organizations'] });
}

function refreshOrg(client: QueryClient, org: SuperadminOrg) {
  refreshOrgLists(client);
  client.invalidateQueries({ queryKey: ['organization', org.id] });
  client.invalidateQueries({ queryKey: ['overview', org.prefix] });
}
