// The apps of an org: read, register, change, deploy, roll back, run and delete.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { App, AppDeployment, AppDetail, AppFromTemplate, AppManifest, AppTemplate, DeployPreview, RunPodPod, ServerPod } from '../../lib/types';

const DEPLOY_POLL_MS = 10_000;
const POD_REFETCH_MS = 30_000;

export const appsPath = (prefix: string) => `/api/dashboard/${prefix}/apps`;
export const appPath = (prefix: string, name: string) => `${appsPath(prefix)}/${name}`;

export function useApps(prefix: string) {
  return useQuery({
    queryKey: ['apps', prefix],
    queryFn: () => api<{ apps: App[] }>(appsPath(prefix)),
    enabled: Boolean(prefix),
    refetchInterval: (query) => pollWhileDeploying(query.state.data?.apps.map((app) => app.latest_deployment)),
  });
}

export function useApp(prefix: string, name: string) {
  return useQuery({
    queryKey: ['app', prefix, name],
    queryFn: () => api<AppDetail>(appPath(prefix, name)),
    refetchInterval: (query) => pollWhileDeploying(query.state.data?.deployments),
  });
}

// null means that the provider has no such pod anymore.
export function useAppPod(prefix: string, app: App) {
  return useQuery({
    queryKey: ['app-pod', prefix, app.name],
    queryFn: () => api<{ pod: RunPodPod | ServerPod | null }>(`${appPath(prefix, app.name)}/pod`),
    enabled: Boolean(app.pod_id),
    retry: false,
    refetchInterval: POD_REFETCH_MS,
  });
}

export function useTemplates(prefix: string) {
  return useQuery({
    queryKey: ['app-templates', prefix],
    queryFn: () => api<{ templates: AppTemplate[] }>(`${appsPath(prefix)}/templates`).then((body) => body.templates),
    enabled: Boolean(prefix),
    staleTime: 300_000,
  });
}

// The manifest is in a file of a repository, or saved here.
export type AppSource = { repo: string; manifest_path: string | null } | { manifest?: AppManifest };

// Registers an app, or changes where its manifest comes from. Only a new app names its provider.
export function useSaveApp(prefix: string, name: string, onSaved?: () => void) {
  const refresh = useRefreshApps(prefix);
  return useMutation({
    mutationFn: (app: AppSource & { provider?: string }) => send<App>(appPath(prefix, name), 'PUT', app),
    onSuccess: () => {
      refresh(name);
      onSaved?.();
    },
  });
}

export type TemplateValues = { name: string; provider: string; values: Record<string, string>; secrets: Record<string, string> };

export function useCreateFromTemplate(prefix: string, template: string, onCreated: (app: AppFromTemplate) => void) {
  const refresh = useRefreshApps(prefix);
  return useMutation({
    mutationFn: (app: TemplateValues) => send<AppFromTemplate>(`${appsPath(prefix)}/templates/${template}`, 'POST', app),
    onSuccess: (app) => {
      refresh(app.name);
      onCreated(app);
    },
  });
}

export type DeployRequest = { tag: string; ref?: string };

// preview asks what the deploy would send to the provider. deploy sends it.
export function useDeploy(prefix: string, name: string, onDeployed: () => void) {
  const refresh = useRefreshApps(prefix);
  const path = `${appPath(prefix, name)}/deploy`;
  const preview = useMutation({
    mutationFn: (request: DeployRequest) => send<DeployPreview>(path, 'POST', { ...request, dry_run: true }),
  });
  const deploy = useMutation({
    mutationFn: (request: DeployRequest) => send(path, 'POST', { ...request, dry_run: false }),
    onSuccess: () => {
      refresh(name);
      onDeployed();
    },
  });
  return { preview, deploy };
}

// The preview loads by itself, because there is nothing to type for a rollback.
export function useRollback(prefix: string, app: App, onRolledBack: () => void) {
  const refresh = useRefreshApps(prefix);
  const path = `${appPath(prefix, app.name)}/rollback`;
  const preview = useQuery({
    queryKey: ['app-rollback', prefix, app.name, app.current_tag],
    queryFn: () => send<DeployPreview>(path, 'POST', { dry_run: true }),
    retry: false,
    gcTime: 0,
  });
  const rollback = useMutation({
    mutationFn: () => send(path, 'POST', {}),
    onSuccess: () => {
      refresh(app.name);
      onRolledBack();
    },
  });
  return { preview, rollback };
}

export type RunAction = 'start' | 'stop' | 'restart';

export function useRunAction(prefix: string, name: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (action: RunAction) => send(`${appPath(prefix, name)}/action`, 'POST', { action }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['app-pod', prefix, name] }),
  });
}

// The answer has the id of the pod, which the delete can leave running.
export function useDeleteApp(prefix: string, name: string, onDeleted: (podId: string | null) => void) {
  const refresh = useRefreshApps(prefix);
  return useMutation({
    mutationFn: () => send<{ deleted: boolean; pod_id: string | null }>(appPath(prefix, name), 'DELETE'),
    onSuccess: (result) => {
      refresh();
      onDeleted(result.pod_id);
    },
  });
}

// The list, the Overview and, with a name, the page of that app load again.
function useRefreshApps(prefix: string) {
  const client = useQueryClient();
  return (name?: string) => {
    client.invalidateQueries({ queryKey: ['apps', prefix] });
    client.invalidateQueries({ queryKey: ['overview', prefix] });
    if (name) client.invalidateQueries({ queryKey: ['app', prefix, name] });
  };
}

const pollWhileDeploying = (deployments?: (AppDeployment | null)[]) =>
  deployments?.some((deployment) => deployment?.status === 'deploying') ? DEPLOY_POLL_MS : false;
