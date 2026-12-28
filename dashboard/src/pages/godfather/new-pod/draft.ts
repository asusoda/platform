// The values of the new pod form, and the request that they make.
import type { MemberSetup, NewPod } from '../../../lib/types';
import { buildMemberSetup, NO_SETUP } from '../member-setup';

// Defaults and limits match pod_request in modules/godfather/pod_spec.py.
const DEFAULT_GPU = 'NVIDIA RTX A4000';
const DEFAULT_CPU = 'cpu3c';
const DEFAULT_MOUNT_PATH = '/workspace';
export const RESERVED_PREFIX = 'GODFATHER_';

export type EnvRow = { key: number; name: string; value: string };

export type PodDraft = {
  name: string;
  image: string;
  isCpu: boolean;
  gpu: string;
  cpuFlavor: string;
  vcpus: string;
  cloud: NewPod['cloud_type'];
  volume: string;
  disk: string;
  mountPath: string;
  env: EnvRow[];
  setup: MemberSetup;
  isPublic: boolean;
  users: string[];
};

export const EMPTY_POD: PodDraft = {
  name: '',
  image: '',
  isCpu: false,
  gpu: DEFAULT_GPU,
  cpuFlavor: DEFAULT_CPU,
  vcpus: '2',
  cloud: 'COMMUNITY',
  volume: '0',
  disk: '20',
  mountPath: DEFAULT_MOUNT_PATH,
  env: [],
  setup: NO_SETUP,
  isPublic: false,
  users: [],
};

// What is wrong with the names of the variables, or null.
export function envProblem(rows: EnvRow[]): string | null {
  const names = rows.map((row) => row.name.trim()).filter(Boolean);
  if (names.some((name) => name.startsWith(RESERVED_PREFIX))) return `Names starting with ${RESERVED_PREFIX} are reserved for the pod image.`;
  if (names.some((name) => !/^[A-Za-z_][A-Za-z0-9_]*$/.test(name))) return 'Use letters, digits and underscores, not starting with a digit.';
  if (new Set(names).size !== names.length) return 'Each name can appear once.';
  return null;
}

export function buildPodRequest(draft: PodDraft, provider: string, requestId: string): NewPod {
  const request: NewPod = {
    provider,
    use_cpu_only: draft.isCpu,
    container_disk_in_gb: Number(draft.disk),
    volume_mount_path: draft.mountPath.trim() || DEFAULT_MOUNT_PATH,
    env: buildEnv(draft.env),
    is_public: draft.isPublic,
    allowed_users: draft.users,
    request_id: requestId,
  };
  if (draft.name.trim()) request.name = draft.name.trim();
  if (draft.image.trim()) request.image_name = draft.image.trim();
  const memberSetup = buildMemberSetup(draft.setup);
  if (memberSetup) request.member_setup = memberSetup;
  if (provider === 'runpod') return { ...request, ...buildRunpodFields(draft) };
  return request;
}

// Rows without a name are left out.
function buildEnv(rows: EnvRow[]): Record<string, string> {
  const env: Record<string, string> = {};
  for (const row of rows) {
    const name = row.name.trim();
    if (name) env[name] = row.value;
  }
  return env;
}

// The hardware, cloud and volume follow the RunPod v2 API, so only RunPod gets them. CPU pods have no volume there.
function buildRunpodFields(draft: PodDraft): Partial<NewPod> {
  if (draft.isCpu) {
    return {
      cloud_type: draft.cloud,
      volume_in_gb: 0,
      cpu_flavor: draft.cpuFlavor.trim() || DEFAULT_CPU,
      vcpu_count: Number(draft.vcpus),
    };
  }
  return { cloud_type: draft.cloud, volume_in_gb: Number(draft.volume), gpu_type_id: draft.gpu.trim() || DEFAULT_GPU };
}
