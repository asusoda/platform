// The form to add a monitor, or to change one. A monitor checks a URL or an app of Hosting.
import type { FormEvent } from 'react';
import { Button, Field, FormActions, Input, Select } from '../../components/ui';
import { type Form, useDraft } from '../../lib/draft';
import type { UptimeMonitor } from '../../lib/types';
import { type MonitorRequest, useSaveMonitor, useUptimeTargets } from './use-monitors';

type MonitorDraft = {
  name: string;
  target_kind: UptimeMonitor['target_kind'];
  target: string;
  expected_status: string;
  interval_minutes: string;
  timeout_seconds: string;
};

const EMPTY: MonitorDraft = {
  name: '',
  target_kind: 'url',
  target: '',
  expected_status: '2xx',
  interval_minutes: '5',
  timeout_seconds: '10',
};

export function MonitorForm({ prefix, monitor, onDone }: { prefix: string; monitor: UptimeMonitor | null; onDone: () => void }) {
  const form = useDraft<MonitorDraft>(monitor ? toDraft(monitor) : EMPTY);
  const { draft, setDraft, set } = form;
  const save = useSaveMonitor(prefix, monitor, onDone);
  // a url is not an app name, so the old target goes when the kind changes.
  const setKind = (kind: string) => setDraft({ ...draft, target_kind: kind as MonitorDraft['target_kind'], target: '' });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(buildMonitor(draft));
  };
  return (
    <form className="grid gap-4 sm:grid-cols-2" onSubmit={submit}>
      <div className="sm:col-span-2">
        <Field label="Name">
          <Input value={draft.name} onChange={set('name')} placeholder="Website" required />
        </Field>
      </div>
      <Field label="Checks">
        <Select value={draft.target_kind} onChange={(event) => setKind(event.target.value)}>
          <option value="url">A URL</option>
          <option value="app">A Hosting app</option>
        </Select>
      </Field>
      <Field label="Expected status">
        <Input value={draft.expected_status} onChange={set('expected_status')} placeholder="2xx" required />
      </Field>
      <div className="sm:col-span-2">
        {draft.target_kind === 'url' ? (
          <Field label="URL">
            <Input type="url" value={draft.target} onChange={set('target')} placeholder="https://example.org/health" required />
          </Field>
        ) : (
          <AppField prefix={prefix} form={form} />
        )}
      </div>
      <Field label="Every (minutes)">
        <Input type="number" min={1} max={1440} value={draft.interval_minutes} onChange={set('interval_minutes')} />
      </Field>
      <Field label="Timeout (seconds)">
        <Input type="number" min={1} max={30} value={draft.timeout_seconds} onChange={set('timeout_seconds')} />
      </Field>
      <div className="sm:col-span-2">
        <FormActions error={save.error}>
          <Button variant="primary" disabled={save.isPending}>
            {monitor ? 'Save' : 'Add monitor'}
          </Button>
          <Button type="button" variant="ghost" onClick={onDone}>
            Cancel
          </Button>
        </FormActions>
      </div>
    </form>
  );
}

function AppField({ prefix, form }: { prefix: string; form: Form<MonitorDraft> }) {
  const targets = useUptimeTargets(prefix);
  const apps = targets.data?.apps ?? [];
  const hint = apps.length ? 'Pick an app' : 'No apps';
  return (
    <Field label="App">
      <Select value={form.draft.target} onChange={form.set('target')} required>
        <option value="">{targets.isLoading ? 'Loading...' : hint}</option>
        {apps.map((app) => (
          <option key={app.name} value={app.name}>
            {app.name}
          </option>
        ))}
      </Select>
    </Field>
  );
}

const toDraft = (monitor: UptimeMonitor): MonitorDraft => ({
  name: monitor.name,
  target_kind: monitor.target_kind,
  target: monitor.target,
  expected_status: monitor.expected_status,
  interval_minutes: String(monitor.interval_minutes),
  timeout_seconds: String(monitor.timeout_seconds),
});

const buildMonitor = (draft: MonitorDraft): MonitorRequest => ({
  ...draft,
  interval_minutes: Number(draft.interval_minutes),
  timeout_seconds: Number(draft.timeout_seconds),
});
