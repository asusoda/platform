// The LeetCode settings of an org: where and when the bot posts the daily question.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { LeetCodeSettings } from '../../lib/types';

type SettingsBody = { settings: LeetCodeSettings; enabled: boolean };
// null turns a value off.
export type LeetCodeRequest = { channel_id: string | null; role_ping: string | null; daily_time: string | null };

const leetCodePath = (orgId: number | undefined) => `/api/organizations/${orgId}/leetcode`;
const leetCodeKey = (orgId: number | undefined) => ['leetcode-settings', orgId];

// orgId is undefined until the list of orgs loads.
export function useLeetCodeSettings(orgId: number | undefined) {
  return useQuery({
    queryKey: leetCodeKey(orgId),
    queryFn: () => api<SettingsBody>(leetCodePath(orgId)),
    enabled: orgId !== undefined,
  });
}

export function useSaveLeetCode(orgId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (request: LeetCodeRequest) => send<{ settings: LeetCodeSettings }>(leetCodePath(orgId), 'PUT', request),
    // The answer has no enabled, so the rest of the old body stays.
    onSuccess: (body) => client.setQueryData(leetCodeKey(orgId), (old: SettingsBody | undefined) => ({ ...old, ...body })),
  });
}
