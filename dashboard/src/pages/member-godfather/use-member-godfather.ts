// What a signed-in member can see of the org's Godfather pods.
import { useQuery } from '@tanstack/react-query';
import { memberApi } from '../member-store/shared';

export type MemberPod = { id: string; name: string; status: string; is_public: boolean; image_current: boolean };
export type MemberSession = { pod_id: string; pod_name: string; title: string; start_at: string; stop_at: string };
export type MemberConnection = { pod_id: string; pod_name: string | null; is_admin: boolean; created_at: string };

export type MemberGodfather = {
  organization: { name: string; prefix: string };
  pods: MemberPod[];
  sessions: MemberSession[];
  connections: MemberConnection[];
  cli: { package: string; install: string };
};

export function useMemberGodfather(prefix: string) {
  return useQuery({
    queryKey: ['member-godfather', prefix],
    queryFn: () => memberApi<MemberGodfather>(`/api/compute/${encodeURIComponent(prefix)}/me`),
    retry: false,
  });
}
