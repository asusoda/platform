// The limits of every org: read them all, and save the ones of one org.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../../lib/api';
import type { AllLimits, LimitChange, OrgLimits } from '../../../lib/types';

const LIMITS_PATH = '/api/superadmin/limits';
const LIMITS_KEY = ['superadmin-limits'];

export function useAllLimits() {
  return useQuery({ queryKey: LIMITS_KEY, queryFn: () => api<AllLimits>(LIMITS_PATH) });
}

export function useSaveLimits(orgId: number, onSaved: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (limits: Record<string, LimitChange>) => send<OrgLimits>(`${LIMITS_PATH}/${orgId}`, 'PUT', { limits }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: LIMITS_KEY });
      onSaved();
    },
  });
}
