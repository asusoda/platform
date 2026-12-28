// The requests of the file browser. Each change to the pod reads the open folder again.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiBlob, send } from '../../../lib/api';
import type { PodFile } from '../../../lib/types';
import { podPath } from '../shared';
import { fileName, joinPath, saveBlob } from './paths';

const MAX_UPLOAD_BYTES = 100_000_000;

const filesPath = (prefix: string, podId: string) => `${podPath(prefix, podId)}/files`;

export function useFolder(prefix: string, podId: string, folder: string) {
  return useQuery({
    queryKey: ['godfather', prefix, 'files', podId, folder],
    queryFn: () =>
      api<{ path: string; files: PodFile[] }>(`${filesPath(prefix, podId)}?path=${encodeURIComponent(folder)}`).then((body) => body.files),
    retry: false,
  });
}

export function useFileActions(prefix: string, podId: string, folder: string) {
  const path = filesPath(prefix, podId);
  const client = useQueryClient();
  const reload = () => client.invalidateQueries({ queryKey: ['godfather', prefix, 'files', podId] });

  const createFolder = useMutation({
    mutationFn: (name: string) => send(`${path}/mkdir`, 'POST', { path: joinPath(folder, name) }),
    onSuccess: () => void reload(),
  });
  const rename = useMutation({
    mutationFn: ({ from, to }: { from: string; to: string }) =>
      send(`${path}/rename`, 'POST', { old_path: joinPath(folder, from), new_path: joinPath(folder, to) }),
    onSuccess: () => void reload(),
  });
  const remove = useMutation({
    mutationFn: (target: string) => send(`${path}/delete`, 'POST', { path: target }),
    onSuccess: reload,
  });
  const upload = useMutation({
    mutationFn: (file: File) => {
      if (file.size > MAX_UPLOAD_BYTES) throw new Error('Uploads are limited to 100 MB.');
      const form = new FormData();
      form.append('file', file);
      form.append('path', folder);
      return api(`${path}/upload`, { method: 'POST', body: form });
    },
    onSuccess: reload,
  });
  const download = useDownload(prefix, podId);
  return { reload, createFolder, rename, remove, upload, download };
}

export type FileActions = ReturnType<typeof useFileActions>;

export function useDownload(prefix: string, podId: string) {
  return useMutation({
    mutationFn: (path: string) => apiBlob(`${filesPath(prefix, podId)}/download`, { method: 'POST', body: JSON.stringify({ path }) }),
    onSuccess: (blob, path) => saveBlob(blob, fileName(path)),
  });
}

export function useFileContent(prefix: string, podId: string, path: string) {
  return useQuery({
    queryKey: ['godfather', prefix, 'file', podId, path],
    queryFn: () => send<{ content: string }>(`${filesPath(prefix, podId)}/read`, 'POST', { path }).then((body) => body.content),
    retry: false,
    gcTime: 0,
  });
}

export function useSaveFile(prefix: string, podId: string, path: string, onSaved: () => Promise<void>) {
  return useMutation({
    mutationFn: (content: string) => send(`${filesPath(prefix, podId)}/write`, 'POST', { path, content }),
    onSuccess: onSaved,
  });
}
