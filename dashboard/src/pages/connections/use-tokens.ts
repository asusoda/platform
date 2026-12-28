// The org's machine tokens: agents that signed in with OAuth, and tokens for services.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { MachineToken, TokenIntegration } from '../../lib/types';

export type TokenList = {
  tokens: MachineToken[];
  scopes: Record<string, string>;
  integrations: TokenIntegration[];
  // Platform scopes and the integrations each one calls for the agent
  uses?: Record<string, string[]>;
  // The scopes that no integration owns, in groups
  groups?: ScopeGroup[];
  // The scopes that give tokens, secrets, keys or the access tokens of members
  admin?: string[];
  // Sets of scopes that the form chooses with one click
  presets?: ScopePreset[];
  // The public URL of the MCP server (null when it has none) and whether clients can connect with OAuth
  mcp?: { url: string | null; oauth: boolean };
};

export type ScopeGroup = { title: string; scopes: string[] };
export type ScopePreset = { key: string; label: string; scopes: string[] };

// For each integration, the repos or the tools that a token is limited to.
export type TokenLimits = Record<string, Record<string, string[]>>;
export type TokenRequest = { name: string; scopes: string[]; limits: TokenLimits };

const tokensPath = (orgId: number) => `/api/organizations/${orgId}/tokens`;

export function useTokens(orgId: number | undefined) {
  return useQuery({
    queryKey: ['tokens', orgId],
    queryFn: () => api<TokenList>(tokensPath(orgId!)),
    enabled: orgId !== undefined,
  });
}

export function useRevokeToken(orgId: number | undefined) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => send(`${tokensPath(orgId!)}/${id}`, 'DELETE'),
    onSuccess: () => client.invalidateQueries({ queryKey: ['tokens', orgId] }),
  });
}

// The answer is the only time that the API gives the token itself.
export function useCreateToken(orgId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (request: TokenRequest) => send<{ token: string }>(tokensPath(orgId), 'POST', { ...request, kind: 'app' }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['tokens', orgId] });
    },
  });
}
