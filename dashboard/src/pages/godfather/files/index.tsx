// The files on a running pod: browse folders, edit text files, upload and download.
import { FolderOpen, Power } from 'lucide-react';
import { useState } from 'react';
import { BusyIcon, Button, Dialog, EmptyState, ErrorNote, ListBody } from '../../../components/ui';
import { ApiError } from '../../../lib/api';
import type { Pod, PodFile } from '../../../lib/types';
import { usePodAction } from '../shared';
import { Editor } from './editor';
import { FileTable } from './file-table';
import { NameForm } from './name-form';
import { HOME } from './paths';
import { Toolbar } from './toolbar';
import { type FileActions, useFileActions, useFolder } from './use-files';

// The pod answers a few seconds after the start.
const START_DELAY_MS = 5000;

// The name form that is open above the list: for a new folder, or for a new name of an entry.
type Naming = 'new folder' | PodFile | null;

export function FilesDialog({ prefix, pod, onClose }: { prefix: string; pod: Pod; onClose: () => void }) {
  return (
    <Dialog open onClose={onClose} wide title={`Files on ${pod.name}`} description="Only the volume is kept when the pod stops.">
      <FileBrowser prefix={prefix} pod={pod} />
    </Dialog>
  );
}

function FileBrowser({ prefix, pod }: { prefix: string; pod: Pod }) {
  const [folder, setFolder] = useState(HOME);
  const [openFile, setOpenFile] = useState<string | null>(null);
  const [naming, setNaming] = useState<Naming>(null);
  const entries = useFolder(prefix, pod.id, folder);
  const actions = useFileActions(prefix, pod.id, folder);
  const actionError = actions.remove.error ?? actions.upload.error ?? actions.download.error;
  const openFolder = (path: string) => {
    setFolder(path);
    setNaming(null);
  };

  if (openFile) return <Editor prefix={prefix} pod={pod} path={openFile} onBack={() => setOpenFile(null)} />;
  if (isNotRunning(entries.error)) return <NotRunning prefix={prefix} pod={pod} onStarted={() => setTimeout(actions.reload, START_DELAY_MS)} />;
  return (
    <div className="space-y-3">
      <Toolbar
        folder={folder}
        isLoading={entries.isFetching}
        isUploading={actions.upload.isPending}
        onOpen={openFolder}
        onReload={actions.reload}
        onNewFolder={() => setNaming('new folder')}
        onUpload={(file) => actions.upload.mutate(file)}
      />
      {actionError ? <ErrorNote error={actionError} /> : null}
      <div className="overflow-hidden rounded-lg border border-line">
        <FolderNameForm naming={naming} actions={actions} onDone={() => setNaming(null)} />
        <ListBody
          loading={entries.isLoading}
          rows={5}
          error={entries.error}
          isEmpty={!entries.data?.length}
          empty={<EmptyState icon={FolderOpen}>This folder is empty.</EmptyState>}
        >
          <FileTable
            folder={folder}
            entries={entries.data ?? []}
            onOpenFolder={openFolder}
            onOpenFile={setOpenFile}
            onDownload={(path) => actions.download.mutate(path)}
            onRename={setNaming}
            onRemove={(path) => actions.remove.mutate(path)}
            isRemoving={actions.remove.isPending}
          />
        </ListBody>
      </div>
      <p className="text-xs text-muted">Click a file to edit it as text, up to 1 MB. Uploads and downloads go up to 100 MB.</p>
    </div>
  );
}

function FolderNameForm({ naming, actions, onDone }: { naming: Naming; actions: FileActions; onDone: () => void }) {
  if (!naming) return null;
  if (naming === 'new folder') {
    return (
      <NameForm
        label="New folder name"
        action="Create"
        isPending={actions.createFolder.isPending}
        error={actions.createFolder.error}
        onSubmit={(name) => actions.createFolder.mutate(name, { onSuccess: onDone })}
        onCancel={onDone}
      />
    );
  }
  return (
    <NameForm
      key={naming.name}
      label={`Rename ${naming.name}`}
      action="Rename"
      initial={naming.name}
      isPending={actions.rename.isPending}
      error={actions.rename.error}
      onSubmit={(name) => actions.rename.mutate({ from: naming.name, to: name }, { onSuccess: onDone })}
      onCancel={onDone}
    />
  );
}

function NotRunning({ prefix, pod, onStarted }: { prefix: string; pod: Pod; onStarted: () => void }) {
  const start = usePodAction(prefix, pod.id);
  return (
    <div className="rounded-lg border border-dashed border-line">
      <EmptyState
        icon={Power}
        title="The pod is not running"
        action={
          <Button variant="primary" disabled={start.isPending} onClick={() => start.mutate('start', { onSuccess: onStarted })}>
            <BusyIcon isBusy={start.isPending} icon={Power} /> Start pod
          </Button>
        }
      >
        Files can be read while the pod runs.
        {start.error ? (
          <div className="mt-3">
            <ErrorNote error={start.error} />
          </div>
        ) : null}
      </EmptyState>
    </div>
  );
}

function isNotRunning(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && error.message.includes('not running');
}
