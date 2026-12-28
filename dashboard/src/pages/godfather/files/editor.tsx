// One text file of a pod, to read and change.
import { ArrowLeft, Download, File, Save } from 'lucide-react';
import { useState } from 'react';
import { BusyIcon, Button, EmptyState, ErrorNote, Mono, SkeletonRows, Textarea, useConfirm } from '../../../components/ui';
import { ApiError } from '../../../lib/api';
import type { Pod } from '../../../lib/types';
import { useDownload, useFileContent, useSaveFile } from './use-files';

export function Editor({ prefix, pod, path, onBack }: { prefix: string; pod: Pod; path: string; onBack: () => void }) {
  // null = you didnt touch it, so show what is on the pod. thats not the same as '', that means you deleted
  // everything.
  const [draft, setDraft] = useState<string | null>(null);
  const file = useFileContent(prefix, pod.id, path);
  const save = useSaveFile(prefix, pod.id, path, () => file.refetch().then(() => setDraft(null)));
  const download = useDownload(prefix, pod.id);
  const confirm = useConfirm();
  const value = draft ?? file.data ?? '';
  const isChanged = draft !== null && draft !== file.data;

  const goBack = async () => {
    if (!isChanged || (await confirm('Discard your changes?', 'Discard'))) onBack();
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" onClick={goBack}>
          <ArrowLeft className="size-4" /> Back
        </Button>
        <Mono className="min-w-0 flex-1 truncate text-fg">{path}</Mono>
        <Button onClick={() => download.mutate(path)} disabled={download.isPending}>
          <BusyIcon isBusy={download.isPending} icon={Download} /> Download
        </Button>
        <Button variant="primary" onClick={() => save.mutate(value)} disabled={!isChanged || save.isPending}>
          <Save className="size-4" /> {save.isPending ? 'Saving...' : 'Save'}
        </Button>
      </div>
      <FileText path={path} value={value} loading={file.isLoading} error={file.error} onChange={setDraft} />
      {save.error ? <ErrorNote error={save.error} /> : null}
      {download.error ? <ErrorNote error={download.error} /> : null}
      {isChanged ? <p className="text-xs text-muted">Unsaved changes. Save replaces the file on the pod.</p> : null}
    </div>
  );
}

function FileText({
  path,
  value,
  loading,
  error,
  onChange,
}: {
  path: string;
  value: string;
  loading: boolean;
  error: Error | null;
  onChange: (text: string) => void;
}) {
  if (loading) {
    return (
      <div className="rounded-lg border border-line">
        <SkeletonRows rows={6} />
      </div>
    );
  }
  if (error) {
    const isTooLarge = error instanceof ApiError && error.status === 413;
    return (
      <div className="rounded-lg border border-dashed border-line">
        <EmptyState icon={File} title={isTooLarge ? 'Too large to edit here' : 'Cannot open this file'}>
          {error.message}
        </EmptyState>
      </div>
    );
  }
  return (
    <Textarea
      aria-label={`Contents of ${path}`}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      spellCheck={false}
      className="h-[55vh] resize-y font-mono text-xs leading-relaxed whitespace-pre"
    />
  );
}
