// The apps of the org, their deploys and pods, and the shared apps of the deployment.
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

interface Deployment {
  id: number;
  tag: string;
  status: string;
  actor: string;
  error: string | null;
  manifest_ref: string | null;
  started_at: string;
  finished_at: string | null;
}

const TELEMETRY_MANIFEST = {
  cloud: 'SECURE',
  disk: 40,
  env: { LOG_LEVEL: 'info' },
  gpu: { count: 1, id: 'NVIDIA RTX A5000' },
  health: { path: '/health', port: 8080 },
  image: 'ghcr.io/robotics-club/rover-telemetry',
  ports: ['8080/http'],
  secret_env: { INFLUX_TOKEN: 'app_rover_influx_token' },
};

const TELEMETRY_POD = {
  id: 'v6h2w9xe',
  name: 'robotics-rover-telemetry',
  status: 'RUNNING',
  image: 'ghcr.io/robotics-club/rover-telemetry:v1.8.2',
  cost: 0.27,
  gpu: { id: 'NVIDIA RTX A5000', count: 1 },
  dataCenterId: 'US-KS-2',
};

export function hostingRoutes(at: At) {
  const apps = buildApps(at);
  const vault = apps[3];
  const telemetry = apps[2];
  return {
    [`/api/dashboard/${ORG.prefix}/hosting/providers` as const]: {
      providers: [
        { name: 'runpod', title: 'RunPod', integration: 'runpod', configured: true },
        { name: 'server', title: 'This server', integration: '', configured: true },
      ],
    },
    [`/api/dashboard/${ORG.prefix}/apps` as const]: { apps },
    [`/api/dashboard/${ORG.prefix}/apps/vault` as const]: { ...vault, deployments: [vault.latest_deployment] },
    [`/api/dashboard/${ORG.prefix}/apps/vault/pod` as const]: {
      pod: { id: 'app-robotics-vault', state: 'running', image: 'docker.io/vaultwarden/server:1.32.0', started_at: at(-1 * DAY), memory_mb: 256, cpus: 0.5, ports: [{ container: 80, host: 8081 }] },
    },
    [`/api/dashboard/${ORG.prefix}/apps/vault/logs` as const]: {
      logs: '[INFO] Rocket has launched from http://0.0.0.0:80\n[INFO] GET /alive 200\n[INFO] GET /api/sync 200\n',
    },
    [`/api/dashboard/${ORG.prefix}/apps/rover-telemetry` as const]: { ...telemetry, deployments: buildTelemetryDeployments(at) },
    [`/api/dashboard/${ORG.prefix}/apps/rover-telemetry/pod` as const]: { pod: TELEMETRY_POD },
    [`/api/dashboard/${ORG.prefix}/apps/rover-telemetry/deploy` as const]: buildDeployPreview('v1.9.0'),
    [`/api/dashboard/${ORG.prefix}/apps/rover-telemetry/rollback` as const]: buildDeployPreview('v1.8.0'),
    [`/api/dashboard/${ORG.prefix}/shared-apps` as const]: {
      apps: [
        {
          name: 'vault',
          kind: 'service',
          description: 'Password manager for every org. Your org gets its own space.',
          url: 'https://vault.example.org',
          access: 'vaultwarden',
          current_tag: '1.32.0',
          subscribers: 3,
          subscribed: true,
          invited: ['ava@robotics.example.org', 'daniel@robotics.example.org'],
        },
      ],
    },
    '/api/superadmin/shared-apps': {
      apps: [
        {
          name: 'vault',
          kind: 'service',
          description: 'Password manager for every org',
          url: 'https://vault.example.org',
          host: 'server',
          provider: 'server',
          manifest: { image: 'docker.io/vaultwarden/server', memory: 256, access: { kind: 'vaultwarden' } },
          repo: null,
          manifest_path: null,
          pod_id: 'shared-vault',
          current_tag: '1.32.0',
          latest_deployment: deployment(at, 70, '1.32.0', 'healthy', -2 * DAY, { actor: 'superadmin:1290000000000000001' }),
          updated_at: at(-2 * DAY),
          subscribers: 3,
        },
      ],
    },
  };
}

export function buildApps(at: At) {
  return [
    {
      name: 'match-scout',
      kind: 'site',
      description: 'Scouting site for match days',
      url: 'https://scout.robotics.example.org',
      host: 'runpod',
      provider: 'runpod',
      manifest: { cpu: { id: 'cpu5c', vcpuCount: 4 }, health: { path: '/healthz', port: 3000 }, image: 'ghcr.io/robotics-club/match-scout', ports: ['3000/http'] },
      repo: 'robotics-club/match-scout',
      manifest_path: 'deploy/platform.app.yaml',
      pod_id: 'p8d3k2mz',
      current_tag: 'v2.0.0-rc1',
      latest_deployment: deployment(at, 52, 'v2.0.0-rc1', 'deploying', -3 * MINUTE, { manifest_ref: 'e81b7c3' }),
      updated_at: at(-3 * MINUTE),
    },
    {
      name: 'parts-inventory',
      kind: 'service',
      description: null,
      url: null,
      host: 'runpod',
      provider: 'runpod',
      manifest: { cpu: { id: 'cpu3c', vcpuCount: 2 }, health: { path: '/health', port: 8000 }, image: 'ghcr.io/robotics-club/parts-inventory', ports: ['8000/http'] },
      repo: null,
      manifest_path: null,
      pod_id: 'r4n7t1qa',
      current_tag: 'v0.4.0',
      latest_deployment: deployment(at, 33, 'v0.4.0', 'healthy', -6 * DAY, { actor: 'officer:1290000000000000101' }),
      updated_at: at(-6 * DAY),
    },
    {
      name: 'rover-telemetry',
      kind: 'agent',
      description: 'Reads rover telemetry and answers questions in Discord',
      url: null,
      host: 'runpod',
      provider: 'runpod',
      manifest: TELEMETRY_MANIFEST,
      repo: 'robotics-club/rover-telemetry',
      manifest_path: 'platform.app.yaml',
      pod_id: 'v6h2w9xe',
      current_tag: 'v1.8.2',
      latest_deployment: buildTelemetryDeployments(at)[0],
      updated_at: at(-2 * HOUR),
    },
    {
      name: 'vault',
      kind: 'service',
      description: 'Password manager for officers',
      url: 'https://vault.robotics.example.org',
      host: 'server',
      provider: 'server',
      manifest: {
        image: 'docker.io/vaultwarden/server',
        memory: 256,
        ports: ['80/http'],
        publish: { 80: 8081 },
        volumes: [{ host: '/var/www/vaultwarden/data', path: '/data' }],
        health: { path: '/alive', port: 80 },
      },
      repo: null,
      manifest_path: null,
      pod_id: 'app-robotics-vault',
      current_tag: '1.32.0',
      latest_deployment: deployment(at, 61, '1.32.0', 'healthy', -1 * DAY, { actor: 'officer:1290000000000000101' }),
      updated_at: at(-1 * DAY),
    },
  ];
}

function buildTelemetryDeployments(at: At) {
  return [
    deployment(at, 41, 'v1.8.2', 'healthy', -2 * HOUR, { manifest_ref: '9f3c2a1' }),
    deployment(at, 40, 'v1.8.1', 'failed', -26 * HOUR, { manifest_ref: '4be71d0', error: 'The health path did not answer in time', finished_at: at(-26 * HOUR + 15 * MINUTE) }),
    deployment(at, 39, 'v1.8.0', 'healthy', -4 * DAY, { manifest_ref: 'c02d9e4', actor: 'officer:1290000000000000101' }),
    deployment(at, 38, 'v1.7.3', 'healthy', -12 * DAY, { manifest_ref: '71aa5b2' }),
  ];
}

const deployment = (
  at: At,
  id: number,
  tag: string,
  status: string,
  offset: number,
  rest: Partial<Deployment> = {},
): Deployment => ({
  id,
  tag,
  status,
  actor: 'token:rover-deploy',
  error: null,
  manifest_ref: null,
  started_at: at(offset),
  finished_at: status === 'deploying' ? null : at(offset + 4 * MINUTE),
  ...rest,
});

// What a deploy would send to the provider, as a dry run answers.
const buildDeployPreview = (tag: string) => ({
  dry_run: true,
  tag,
  manifest: TELEMETRY_MANIFEST,
  request: {
    method: 'PATCH',
    path: '/pods/v6h2w9xe',
    body: {
      image: `ghcr.io/robotics-club/rover-telemetry:${tag}`,
      env: { LOG_LEVEL: 'info', INFLUX_TOKEN: '(secret)' },
      disk: 40,
      ports: ['8080/http'],
    },
  },
});
