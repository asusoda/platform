// The org's pods: their sessions, members and files.
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

// A session on the schedule of a pod. The overview lists these; the pod's sessions route adds the other fields.
interface ScheduledSession {
  pod_id: string;
  title: string | null;
  start_at: string;
  stop_at: string;
}

export interface PodSession extends ScheduledSession {
  id: number;
  started: boolean;
  finished: boolean;
  created_by: string;
}

// A member who connected to a pod: Discord id, name, username, admin or not, and when.
type PodLoginRow = [discord_id: string, name: string, username: string, is_admin: boolean, offset: number];

const README = [
  '# Intro to PyTorch',
  '',
  'Workshop files for the Robotics Club. Everything in /workspace is kept when the pod stops.',
  '',
  '1. pip install -r requirements.txt',
  '2. python train.py --epochs 3',
  '',
].join('\n');

export function godfatherRoutes(at: At) {
  const pods = buildPods(at);
  const sessions = buildPodSessions(at);
  return {
    [`/api/compute/${ORG.prefix}/pods` as const]: { pods },
    [`/api/compute/${ORG.prefix}/settings` as const]: {
      settings: { pod_image: 'theaisocietyasu/workshop-base:latest', deployment_pod_image: 'ghcr.io/theaisocietyasu/godfather-base:latest' },
    },
    ...Object.fromEntries(
      pods.map((pod) => [
        `/api/compute/${ORG.prefix}/pods/${pod.id}/sessions`,
        { sessions: sessions.filter((session) => session.pod_id === pod.id) },
      ]),
    ),
    [`/api/compute/${ORG.prefix}/members` as const]: {
      members: [
        ['Ava Chen', 'avachen'],
        ['Daniel Ortiz', 'dortiz'],
        ['Maya Patel', 'mayap'],
        ['Noah Kim', 'noahk'],
        ['Priya Singh', 'priya.s'],
        ['Sam Rivera', 'samr'],
      ].map(([name, username], index) => ({ id: String(410000000000000000n + BigInt(index)), name, username, avatar: null })),
      total: 214,
    },
    [`/api/compute/${ORG.prefix}/pods/m3v8c1tz/members` as const]: {
      pod_id: 'm3v8c1tz',
      access: {
        is_public: false,
        allowed: [
          { discord_id: '1290000000000000201', name: 'Maya Patel' },
          { discord_id: '1290000000000000202', name: 'Noah Kim' },
          { discord_id: '1290000000000000203', name: null },
        ],
      },
      recent: (
        [
          ['1290000000000000201', 'Maya Patel', 'mayap', false, -25 * MINUTE],
          ['1290000000000000101', 'Ava Chen', 'avachen', true, -70 * MINUTE],
          ['1290000000000000202', 'Noah Kim', 'noahk', false, -5 * HOUR],
          ['1290000000000000201', 'Maya Patel', 'mayap', false, -DAY - 3 * HOUR],
          ['1290000000000000202', 'Noah Kim', 'noahk', false, -3 * DAY],
        ] satisfies PodLoginRow[]
      ).map(([discord_id, name, username, is_admin, offset]) => ({ discord_id, name, username, is_admin, created_at: at(offset) })),
    },
    [`/api/compute/${ORG.prefix}/pods/m3v8c1tz/members/connected` as const]: {
      pod_id: 'm3v8c1tz',
      state: 'known',
      reason: null,
      sessions: [
        { username: 'mayap', is_admin: false, seconds: 1500, discord_id: '1290000000000000201', name: 'Maya Patel' },
        { username: 'avachen', is_admin: true, seconds: 640, discord_id: '1290000000000000101', name: 'Ava Chen' },
      ],
    },
    [`/api/compute/${ORG.prefix}/pods/7kq2x9ab/members` as const]: { pod_id: '7kq2x9ab', access: { is_public: true, allowed: [] }, recent: [] },
    [`/api/compute/${ORG.prefix}/pods/7kq2x9ab/members/connected` as const]: {
      pod_id: '7kq2x9ab',
      state: 'unknown',
      reason: 'The pod image has no godfather-login, so its sessions cannot be read',
      sessions: [],
    },
    [`/api/compute/${ORG.prefix}/pods/7kq2x9ab/files` as const]: { path: '/workspace', files: buildFiles(at) },
    [`/api/compute/${ORG.prefix}/pods/7kq2x9ab/files/read` as const]: { path: '/workspace/README.md', content: README },
  };
}

// The pods and the next sessions, as the overview lists them.
export function buildPodSummary(at: At) {
  const pods = [
    { pod_id: '7kq2x9ab', name: 'Workshop GPU (A40)', public: true },
    { pod_id: 'm3v8c1tz', name: 'Rover vision training', public: false },
    { pod_id: 'q9w4e2rd', name: 'Simulation (CPU)', public: false },
  ];
  const sessions: ScheduledSession[] = [
    { pod_id: '7kq2x9ab', title: 'Intro to PyTorch', start_at: at(2 * DAY + 3 * HOUR), stop_at: at(2 * DAY + 5 * HOUR) },
    { pod_id: 'q9w4e2rd', title: 'ROS 2 navigation lab', start_at: at(4 * DAY + 2 * HOUR), stop_at: at(4 * DAY + 5 * HOUR) },
    { pod_id: '7kq2x9ab', title: 'Object detection with YOLO', start_at: at(9 * DAY), stop_at: at(9 * DAY + 2 * HOUR) },
    { pod_id: 'm3v8c1tz', title: 'Vision team training run', start_at: at(11 * DAY), stop_at: at(11 * DAY + 8 * HOUR) },
  ];
  return { pods, sessions };
}

// Live pods from GET /api/compute/<org>/pods; machine and cost_per_hour come from RunPod.
function buildPods(at: At) {
  return [
    {
      id: '7kq2x9ab',
      provider: 'runpod',
      name: 'Workshop GPU (A40)',
      status: 'RUNNING',
      is_public: true,
      allowed_users: [],
      created_by: '1290000000000000101',
      created_at: at(-21 * DAY),
      machine: { gpuTypeId: 'NVIDIA A40', gpuType: { displayName: 'A40' }, location: 'US' },
      cost_per_hour: 0.39,
    },
    {
      id: 'm3v8c1tz',
      provider: 'runpod',
      name: 'Rover vision training',
      status: 'RUNNING',
      is_public: false,
      allowed_users: ['1290000000000000201', '1290000000000000202', '1290000000000000203'],
      created_by: '1290000000000000101',
      created_at: at(-9 * DAY),
      machine: { gpuTypeId: 'NVIDIA GeForce RTX 4090', gpuType: { displayName: 'RTX 4090' }, location: 'CA' },
      cost_per_hour: 0.69,
    },
    {
      id: 'q9w4e2rd',
      provider: 'runpod',
      name: 'Simulation (CPU)',
      status: 'EXITED',
      is_public: false,
      allowed_users: [],
      created_by: '1290000000000000101',
      created_at: at(-3 * DAY),
      machine: { cpuTypeId: 'cpu3c', location: 'US' },
      cost_per_hour: 0.006,
    },
  ];
}

function buildPodSessions(at: At): PodSession[] {
  return [
    { id: 41, pod_id: '7kq2x9ab', title: 'Welcome workshop', start_at: at(-6 * DAY), stop_at: at(-6 * DAY + 2 * HOUR), started: true, finished: true, created_by: '1290000000000000101' },
    { id: 42, pod_id: '7kq2x9ab', title: 'Intro to PyTorch', start_at: at(2 * DAY + 3 * HOUR), stop_at: at(2 * DAY + 5 * HOUR), started: false, finished: false, created_by: '1290000000000000101' },
    { id: 43, pod_id: '7kq2x9ab', title: 'Object detection with YOLO', start_at: at(9 * DAY), stop_at: at(9 * DAY + 2 * HOUR), started: false, finished: false, created_by: '1290000000000000101' },
  ];
}

function buildFiles(at: At) {
  // The pod sends the time of a file in seconds.
  const seconds = (offset: number) => Math.floor(Date.parse(at(offset)) / 1000);
  return [
    { name: 'datasets', type: 'directory', size: 4096, modified: seconds(-2 * DAY), permissions: '755' },
    { name: 'notebooks', type: 'directory', size: 4096, modified: seconds(-5 * HOUR), permissions: '755' },
    { name: 'runs', type: 'directory', size: 4096, modified: seconds(-40 * MINUTE), permissions: '755' },
    { name: 'README.md', type: 'file', size: 1832, modified: seconds(-3 * DAY), permissions: '644' },
    { name: 'requirements.txt', type: 'file', size: 214, modified: seconds(-3 * DAY), permissions: '644' },
    { name: 'train.py', type: 'file', size: 6120, modified: seconds(-50 * MINUTE), permissions: '644' },
    { name: 'yolov8n.pt', type: 'file', size: 6_534_387, modified: seconds(-6 * DAY), permissions: '644' },
  ];
}
