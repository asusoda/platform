// The apps the deployment owns: read, register, deploy, roll back and set secrets.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../../lib/api';
import type { SharedAppAdmin } from '../../../lib/types';

const APPS_PATH = '/api/superadmin/shared-apps';
const APPS_KEY = ['superadmin-shared-apps'];
const APPS_REFETCH_MS = 30_000;

const appPath = (name: string) => `${APPS_PATH}/${name}`;

export function useSharedApps() {
  return useQuery({ queryKey: APPS_KEY, queryFn: () => api<{ apps: SharedAppAdmin[] }>(APPS_PATH), refetchInterval: APPS_REFETCH_MS });
}

// manifest is the JSON text from the form. Text that is not JSON shows as the error of the save.
export function useRegisterApp(onSaved: () => void) {
  const refresh = useRefreshSharedApps();
  return useMutation({
    mutationFn: ({ name, manifest }: { name: string; manifest: string }) => send(appPath(name), 'PUT', { manifest: JSON.parse(manifest) }),
    onSuccess: () => {
      refresh();
      onSaved();
    },
  });
}

export function useDeployApp(app: SharedAppAdmin, onStarted: () => void) {
  const refresh = useRefreshSharedApps();
  return useMutation({
    mutationFn: (tag: string) => send(`${appPath(app.name)}/deploy`, 'POST', { tag }),
    onSuccess: () => {
      refresh();
      onStarted();
    },
  });
}

export function useRollBackApp() {
  const refresh = useRefreshSharedApps();
  return useMutation({ mutationFn: (name: string) => send(`${appPath(name)}/rollback`, 'POST', {}), onSuccess: refresh });
}

export function useSaveAppSecret(app: SharedAppAdmin, onSaved: () => void) {
  return useMutation({
    mutationFn: ({ key, value }: { key: string; value: string }) => send(`${appPath(app.name)}/secrets`, 'PUT', { secrets: { [key]: value } }),
    onSuccess: onSaved,
  });
}

function useRefreshSharedApps() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: APPS_KEY });
}
