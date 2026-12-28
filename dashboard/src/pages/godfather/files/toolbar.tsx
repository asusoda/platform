// The bar above the file list: the path of the open folder, and the buttons for a new folder and an upload.
import { ArrowUp, ChevronRight, FolderPlus, RefreshCw, Upload } from 'lucide-react';
import { type ChangeEvent, useRef } from 'react';
import { BusyIcon, Button, cx } from '../../../components/ui';
import { parentPath } from './paths';

export function Toolbar({
  folder,
  isLoading,
  isUploading,
  onOpen,
  onReload,
  onNewFolder,
  onUpload,
}: {
  folder: string;
  isLoading: boolean;
  isUploading: boolean;
  onOpen: (folder: string) => void;
  onReload: () => void;
  onNewFolder: () => void;
  onUpload: (file: File) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="flex min-w-0 flex-1 basis-60 items-center gap-1 rounded-md border border-line bg-panel-2/40 px-1.5 py-1">
        <Button
          variant="ghost"
          size="icon"
          className="size-6"
          aria-label="Up one folder"
          title="Up"
          disabled={folder === '/'}
          onClick={() => onOpen(parentPath(folder))}
        >
          <ArrowUp className="size-3.5" />
        </Button>
        <Breadcrumbs folder={folder} onOpen={onOpen} />
      </div>
      <div className="flex items-center gap-1">
        <Button variant="ghost" size="icon" aria-label="Refresh" title="Refresh" onClick={onReload}>
          <RefreshCw className={cx('size-4', isLoading && 'animate-spin')} />
        </Button>
        <Button onClick={onNewFolder}>
          <FolderPlus className="size-4" /> <span className="hidden sm:inline">New folder</span>
        </Button>
        <UploadButton isUploading={isUploading} onUpload={onUpload} />
      </div>
    </div>
  );
}

function Breadcrumbs({ folder, onOpen }: { folder: string; onOpen: (folder: string) => void }) {
  const names = folder.split('/').filter(Boolean);
  return (
    <nav aria-label="Folder" className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto font-mono text-xs">
      <button type="button" onClick={() => onOpen('/')} className="shrink-0 cursor-pointer rounded px-1 py-0.5 text-muted hover:bg-panel-2 hover:text-fg">
        /
      </button>
      {names.map((name, index) => {
        const path = `/${names.slice(0, index + 1).join('/')}`;
        const isLast = index === names.length - 1;
        return (
          <span key={path} className="flex shrink-0 items-center gap-0.5">
            {index ? <ChevronRight className="size-3 text-muted/60" /> : null}
            <button
              type="button"
              onClick={() => onOpen(path)}
              aria-current={isLast ? 'page' : undefined}
              className={cx('cursor-pointer rounded px-1 py-0.5 hover:bg-panel-2', isLast ? 'font-medium text-fg' : 'text-muted hover:text-fg')}
            >
              {name}
            </button>
          </span>
        );
      })}
    </nav>
  );
}

function UploadButton({ isUploading, onUpload }: { isUploading: boolean; onUpload: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const onPick = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) onUpload(file);
    // Empties the field, so the same file can be picked again
    event.target.value = '';
  };
  return (
    <>
      <Button onClick={() => input.current?.click()} disabled={isUploading}>
        <BusyIcon isBusy={isUploading} icon={Upload} />
        <span className="hidden sm:inline">{isUploading ? 'Uploading...' : 'Upload'}</span>
      </Button>
      <input ref={input} type="file" className="hidden" aria-label="Upload a file" onChange={onPick} />
    </>
  );
}
