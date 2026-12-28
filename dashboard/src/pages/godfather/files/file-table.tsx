// The files and folders of the open folder.
import { Download, File, Folder, Pencil } from 'lucide-react';
import { Button, DeleteButton, Table, Td, TextButton, Th, Tr } from '../../../components/ui';
import { bytes, timeAgo } from '../../../lib/format';
import type { PodFile } from '../../../lib/types';
import { joinPath } from './paths';

type RowActions = {
  onOpenFolder: (path: string) => void;
  onOpenFile: (path: string) => void;
  onDownload: (path: string) => void;
  onRename: (entry: PodFile) => void;
  onRemove: (path: string) => void;
  isRemoving: boolean;
};

export function FileTable({ folder, entries, ...actions }: { folder: string; entries: PodFile[] } & RowActions) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Name</Th>
          <Th className="hidden text-right sm:table-cell">Size</Th>
          <Th className="hidden md:table-cell">Modified</Th>
          <Th>
            <span className="sr-only">Actions</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {entries.map((entry) => (
          <FileRow key={entry.name} entry={entry} path={joinPath(folder, entry.name)} {...actions} />
        ))}
      </tbody>
    </Table>
  );
}

function FileRow({
  entry,
  path,
  onOpenFolder,
  onOpenFile,
  onDownload,
  onRename,
  onRemove,
  isRemoving,
}: { entry: PodFile; path: string } & RowActions) {
  const isFolder = entry.type === 'directory';
  const modified = entry.modified ? new Date(entry.modified * 1000) : null;
  return (
    <Tr>
      <Td className="h-10 w-full max-w-0">
        <TextButton
          tone="strong"
          onClick={() => (isFolder ? onOpenFolder(path) : onOpenFile(path))}
          className="flex max-w-full items-center gap-2 font-normal"
          title={isFolder ? `Open ${entry.name}` : `Edit ${entry.name}`}
        >
          {isFolder ? <Folder className="size-4 shrink-0 text-info" /> : <File className="size-4 shrink-0 text-muted" />}
          <span className="truncate">{entry.name}</span>
        </TextButton>
      </Td>
      <Td className="hidden h-10 text-right text-xs whitespace-nowrap text-muted tabular-nums sm:table-cell">
        {isFolder ? '-' : bytes(entry.size)}
      </Td>
      <Td className="hidden h-10 text-xs whitespace-nowrap text-muted tabular-nums md:table-cell" title={modified?.toLocaleString()}>
        {modified ? timeAgo(modified.toISOString()) : '-'}
      </Td>
      <Td className="h-10 py-1 pr-2 pl-0">
        <div className="flex items-center justify-end">
          {isFolder ? null : (
            <Button variant="ghost" size="icon" aria-label={`Download ${entry.name}`} title="Download" onClick={() => onDownload(path)}>
              <Download className="size-4" />
            </Button>
          )}
          <Button variant="ghost" size="icon" aria-label={`Rename ${entry.name}`} title="Rename" onClick={() => onRename(entry)}>
            <Pencil className="size-4" />
          </Button>
          <DeleteButton
            label={`Delete ${entry.name}`}
            question={isFolder ? `Delete ${path} and everything in it?` : `Delete ${path}?`}
            disabled={isRemoving}
            onDelete={() => onRemove(path)}
          />
        </div>
      </Td>
    </Tr>
  );
}
