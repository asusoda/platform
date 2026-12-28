// Uploads the check-ins of an event as a CSV file, then shows the import while it runs.
import { useQueryClient } from '@tanstack/react-query';
import { Upload } from 'lucide-react';
import { type FormEvent, useEffect, useState } from 'react';
import { Button, Dialog, ErrorNote, Field, FormActions, Input, OkNote, Table, Td, Th, Tr } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import type { PointsImport } from '../../lib/types';
import { ImportProgress } from './import-progress';
import { isImportRunning, refreshPoints, usePointsImport, useUploadCheckIns } from './queries';

export function UploadDialog({ prefix, open, onClose }: { prefix: string; open: boolean; onClose: () => void }) {
  const client = useQueryClient();
  const [importId, setImportId] = useState<number | null>(null);
  // The query keeps polling after the dialog closes, and the Points page shows the run while it runs
  const { data: run, error } = usePointsImport(prefix, importId);
  useEffect(() => {
    // Each batch of the import adds points, so the totals load again as it runs and when it ends
    if (run) refreshPoints(client, prefix);
  }, [client, prefix, run?.rows_done, run?.status]);

  // A run that is not done stays in the dialog, so the officer can open it again to look
  const close = () => {
    if (!isImportRunning(run)) setImportId(null);
    onClose();
  };
  return (
    <Dialog
      open={open}
      onClose={close}
      title="Upload event check-ins"
      description="Gives points to each checked-in row, once per email."
      wide={Boolean(importId)}
    >
      {importId === null ? (
        <UploadForm prefix={prefix} onStarted={setImportId} onCancel={close} />
      ) : (
        <div className="space-y-4">
          {error ? <ErrorNote error={error} /> : <ImportStatus run={run} />}
          <FormActions>
            <Button onClick={close}>{isImportRunning(run) ? 'Close, keep importing' : 'Close'}</Button>
          </FormActions>
        </div>
      )}
    </Dialog>
  );
}

function UploadForm({ prefix, onStarted, onCancel }: { prefix: string; onStarted: (importId: number) => void; onCancel: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const { draft, set } = useDraft({ event: '', points: '' });
  const upload = useUploadCheckIns(prefix, onStarted);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (file) upload.mutate({ file, ...draft });
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="CSV file" hint="Columns: Email, First Name, Last Name and Checked-In Date.">
        <Input
          type="file"
          accept=".csv,text/csv"
          required
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="h-auto py-1.5 file:mr-3 file:cursor-pointer file:rounded file:border-0 file:bg-panel-2 file:px-2 file:py-1 file:text-sm"
        />
      </Field>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Event">
          <Input value={draft.event} onChange={set('event')} placeholder="Build night" required />
        </Field>
        <Field label="Points for each member" hint="A whole number.">
          <Input type="number" step={1} value={draft.points} onChange={set('points')} placeholder="10" required />
        </Field>
      </div>
      <FormActions error={upload.error}>
        <Button variant="primary" disabled={!file || !draft.event || !draft.points || upload.isPending}>
          <Upload className="size-4" /> Upload
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

// The progress while the run goes, then the counts and the rows that failed. run is undefined before the first answer.
function ImportStatus({ run }: { run?: PointsImport }) {
  if (!run) return <ImportProgress done={0} total={null} />;
  if (isImportRunning(run)) return <ImportProgress done={run.rows_done} total={run.rows_total} />;
  const counts = `${run.awarded} awarded, ${run.skipped} duplicate ${run.skipped === 1 ? 'row' : 'rows'} skipped, ${run.errors.length} failed.`;
  return (
    <div className="space-y-4">
      {run.status === 'failed' ? <ErrorNote error={`The import stopped. ${counts}`} /> : <OkNote>Import done. {counts}</OkNote>}
      {run.errors.length ? <FailedRows errors={run.errors} /> : null}
    </div>
  );
}

function FailedRows({ errors }: { errors: PointsImport['errors'] }) {
  return (
    <div className="max-h-72 overflow-y-auto rounded-lg border border-line">
      <Table>
        <thead>
          <tr>
            <Th className="w-16">Row</Th>
            <Th>Email</Th>
            <Th>Problem</Th>
          </tr>
        </thead>
        <tbody>
          {errors.map((error, index) => (
            <Tr key={`${error.row}-${index}`}>
              <Td className="text-muted tabular-nums">{error.row}</Td>
              <Td className="max-w-40 truncate">{error.email ?? <span className="text-muted">None</span>}</Td>
              <Td className="text-pretty">{error.message}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
