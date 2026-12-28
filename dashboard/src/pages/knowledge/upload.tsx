// The form that uploads documents. The API indexes them at once and answers with a line for each file.
import { useMutation } from '@tanstack/react-query';
import { FileUp, Upload } from 'lucide-react';
import { type ChangeEvent, type DragEvent, type FormEvent, useRef, useState } from 'react';
import { Badge, BusyIcon, Button, CheckOption, cx, Dot, Field, FormActions, Input, Mono, TextButton } from '../../components/ui';
import { api } from '../../lib/api';
import { bytes, type Tone } from '../../lib/format';
import type { UploadResult } from '../../lib/types';
import { CategorySuggestions, knowledgePath } from './shared';

// the server checks all of this again. this is only so you find out now and not after uploading 25 MB.
// Limits from modules/knowledge/documents.py.
const UPLOAD_TYPES = ['.txt', '.md', '.markdown', '.csv', '.html', '.htm', '.pdf', '.docx'];
const MAX_FILES = 20;
const MAX_FILE_BYTES = 10_000_000;
const MAX_TOTAL_BYTES = 25_000_000;
const FOLDER_PATTERN = /^[a-z0-9][a-z0-9_-]{0,40}$/;

export function UploadForm({
  prefix,
  categories,
  canPublish,
  onUploaded,
  onCancel,
}: {
  prefix: string;
  categories: string[];
  canPublish: boolean;
  onUploaded: () => void;
  onCancel: () => void;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [folder, setFolder] = useState('upload');
  const [category, setCategory] = useState('documents');
  const [isPublic, setIsPublic] = useState(false);
  const upload = useMutation({
    mutationFn: () => {
      const form = new FormData();
      for (const file of files) form.append('files', file);
      form.append('folder', folder);
      form.append('category', category.trim());
      if (isPublic) form.append('public', 'true');
      return api<UploadResult>(`${knowledgePath(prefix)}/documents`, { method: 'POST', body: form });
    },
    onSuccess: onUploaded,
  });

  const problem = filesProblem(files);
  const isFolderValid = FOLDER_PATTERN.test(folder);
  const isReady = files.length > 0 && !problem && isFolderValid && Boolean(category.trim()) && !upload.isPending;
  const addFiles = (picked: File[]) => {
    const names = new Set(files.map((file) => file.name));
    setFiles([...files, ...picked.filter((file) => !names.has(file.name))]);
    upload.reset();
  };
  const startOver = () => {
    setFiles([]);
    upload.reset();
  };

  if (upload.data) return <UploadReport result={upload.data} onDone={onCancel} onMore={startOver} />;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (isReady) upload.mutate();
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <FilePicker onPick={addFiles} />
      <PickedFiles files={files} onRemove={(file) => setFiles(files.filter((other) => other !== file))} />
      <div className="grid gap-5 sm:grid-cols-2">
        <Field
          label="Folder"
          hint={isFolderValid ? `Keys are ${folder}/<file name>. The same name again replaces the file.` : 'Lower case letters, digits, _ and -.'}
        >
          <Input value={folder} onChange={(event) => setFolder(event.target.value.trim())} className="font-mono" aria-invalid={!isFolderValid} />
        </Field>
        <Field label="Category" hint="Agents can search one category at a time.">
          <Input value={category} onChange={(event) => setCategory(event.target.value)} list="upload-categories" required />
        </Field>
      </div>
      <CategorySuggestions id="upload-categories" categories={categories} />
      {canPublish ? (
        <CheckOption checked={isPublic} onChange={setIsPublic} title="Public">
          The agents of every org can search these documents.
        </CheckOption>
      ) : null}
      <FormActions error={problem ?? upload.error}>
        <Button variant="primary" disabled={!isReady}>
          <BusyIcon isBusy={upload.isPending} icon={Upload} />
          {uploadLabel(files.length, upload.isPending)}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

// The area that takes files: a drop, or a click that opens the file window.
function FilePicker({ onPick }: { onPick: (files: File[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setIsDragging(false);
    onPick([...event.dataTransfer.files]);
  };
  const onChange = (event: ChangeEvent<HTMLInputElement>) => {
    onPick([...(event.target.files ?? [])]);
    // Empties the field, so the same file can be picked again
    event.target.value = '';
  };
  return (
    <>
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={onDrop}
        className={cx(
          'flex w-full cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed px-4 py-8 text-center transition-colors',
          isDragging ? 'border-fg bg-panel-2' : 'border-line hover:bg-panel-2/50',
        )}
      >
        <FileUp className="size-6 text-muted" />
        <span className="text-sm font-medium">Drop files here or choose files</span>
        <span className="text-xs text-muted">
          PDF, Word (.docx), Markdown, HTML, text or CSV. Up to {MAX_FILES} files, {megabytes(MAX_FILE_BYTES)} each.
        </span>
      </button>
      <input ref={input} type="file" multiple accept={UPLOAD_TYPES.join(',')} className="hidden" onChange={onChange} />
    </>
  );
}

function PickedFiles({ files, onRemove }: { files: File[]; onRemove: (file: File) => void }) {
  if (!files.length) return null;
  const hasBadFile = files.some((file) => !isReadable(file) || isTooLarge(file));
  return (
    <>
      <ul className="max-h-48 divide-y divide-line overflow-y-auto rounded-lg border border-line">
        {files.map((file) => (
          <li key={file.name} className="flex items-center gap-2 px-3 py-1.5 text-sm">
            <span className="min-w-0 flex-1 truncate">{file.name}</span>
            {isReadable(file) ? null : <Badge tone="bad">type not read</Badge>}
            {isTooLarge(file) ? <Badge tone="bad">too large</Badge> : null}
            <span className="text-xs text-muted tabular-nums">{bytes(file.size)}</span>
            <TextButton onClick={() => onRemove(file)}>Remove</TextButton>
          </li>
        ))}
      </ul>
      {hasBadFile ? <p className="text-xs text-muted">Files marked in red fail; the others are still indexed.</p> : null}
    </>
  );
}

function UploadReport({ result, onDone, onMore }: { result: UploadResult; onDone: () => void; onMore: () => void }) {
  return (
    <div className="space-y-4">
      <p className="text-sm">
        {result.indexed} indexed, {result.unchanged} unchanged, {result.failed} failed.
      </p>
      <ul className="divide-y divide-line rounded-lg border border-line">
        {result.files.map((file) => (
          <li key={file.key + file.file} className="flex items-start gap-2.5 px-3 py-2 text-sm">
            <span className="mt-1.5">
              <Dot tone={fileTone(file)} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate">{file.file}</div>
              {file.error ? (
                <div className="text-xs text-bad">{file.error}</div>
              ) : (
                <div className="text-xs text-muted">
                  <Mono>{file.key}</Mono> · {file.chunks} passages{file.changed ? '' : ', unchanged'}
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>
      <FormActions>
        <Button variant="primary" onClick={onDone}>
          Done
        </Button>
        <Button variant="ghost" onClick={onMore}>
          Upload more
        </Button>
      </FormActions>
    </div>
  );
}

function fileTone(file: UploadResult['files'][number]): Tone {
  if (file.error) return 'bad';
  return file.changed ? 'ok' : 'muted';
}

// What is wrong with the files together, or null. A single bad file only fails itself.
function filesProblem(files: File[]): string | null {
  if (files.length > MAX_FILES) return `Pick at most ${MAX_FILES} files.`;
  const total = files.reduce((sum, file) => sum + file.size, 0);
  if (total > MAX_TOTAL_BYTES) return `The files together are ${bytes(total)}; the limit is ${megabytes(MAX_TOTAL_BYTES)}.`;
  return null;
}

function uploadLabel(fileCount: number, isPending: boolean): string {
  if (isPending) return 'Indexing';
  return fileCount > 1 ? `Upload ${fileCount} files` : 'Upload';
}

const isReadable = (file: File) => UPLOAD_TYPES.some((ending) => file.name.toLowerCase().endsWith(ending));
const isTooLarge = (file: File) => file.size > MAX_FILE_BYTES;
const megabytes = (size: number) => `${size / 1_000_000} MB`;
