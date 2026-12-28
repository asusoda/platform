// The form for the keys of one integration. A saved secret is never shown, so its field starts empty.
import type { FormEvent } from 'react';
import { BusyIcon, Button, Field, FormActions, Input, Textarea } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import { timeAgo } from '../../lib/format';
import type { Integration, IntegrationField } from '../../lib/types';
import { type FieldValues, useSaveIntegration } from './use-integration';

export function KeysForm({ prefix, integration, onDone }: { prefix: string; integration: Integration; onDone: () => void }) {
  const { fields } = integration;
  const { draft, setDraft } = useDraft<Record<string, string>>(() => toDraft(fields));
  const save = useSaveIntegration(prefix, integration, onDone);
  const changed = changedValues(fields, draft);
  const hasChange = Object.keys(changed).length > 0;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (hasChange) save.mutate(changed);
  };
  const disconnect = () => save.mutate(Object.fromEntries(fields.map((field) => [field.name, null])));
  return (
    <form className="space-y-5" onSubmit={submit}>
      {fields.map((field) => (
        <KeyField
          key={field.name}
          field={field}
          value={draft[field.name] ?? ''}
          onChange={(value) => setDraft({ ...draft, [field.name]: value })}
        />
      ))}
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!hasChange || save.isPending}>
          <BusyIcon isBusy={save.isPending} />
          Save
        </Button>
        {fields.some((field) => field.set) ? (
          <Button type="button" variant="danger" disabled={save.isPending} onClick={disconnect}>
            Disconnect
          </Button>
        ) : null}
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

type KeyFieldProps = { field: IntegrationField; value: string; onChange: (value: string) => void };

function KeyField({ field, value, onChange }: KeyFieldProps) {
  const label = field.optional ? `${field.label} (optional)` : field.label;
  const hint = field.set && field.secret ? `Saved ${timeAgo(field.updated_at)}. Leave empty to keep it. ${field.hint}` : field.hint;
  return (
    <Field label={label} hint={hint}>
      {field.kind === 'json' ? (
        <JsonInput field={field} value={value} onChange={onChange} />
      ) : (
        <Input
          type={inputType(field)}
          autoComplete="off"
          className={field.secret ? undefined : 'font-mono text-xs'}
          value={value}
          placeholder={placeholder(field)}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </Field>
  );
}

// A key that is a JSON file, such as a Google service account: paste the text or pick the file.
function JsonInput({ field, value, onChange }: KeyFieldProps) {
  const readFile = async (file: File | undefined) => {
    if (file) onChange(await file.text());
  };
  return (
    <div className="space-y-2">
      <Textarea
        rows={5}
        className="font-mono text-xs"
        value={value}
        placeholder={field.set ? 'Saved' : '{ "type": "service_account", ... }'}
        onChange={(event) => onChange(event.target.value)}
      />
      <input
        type="file"
        accept="application/json,.json"
        aria-label={`${field.label} file`}
        className="text-xs text-muted file:mr-2 file:cursor-pointer file:rounded-md file:border file:border-line file:bg-panel file:px-2 file:py-1 file:text-xs"
        onChange={(event) => void readFile(event.target.files?.[0])}
      />
    </div>
  );
}

function inputType(field: IntegrationField): 'password' | 'url' | 'text' {
  if (field.secret) return 'password';
  return field.kind === 'url' ? 'url' : 'text';
}

function placeholder(field: IntegrationField): string {
  if (field.set && field.secret) return 'Saved';
  return field.kind === 'url' ? 'https://' : '';
}

// Fields that are not secret start with their saved value.
function toDraft(fields: IntegrationField[]): Record<string, string> {
  return Object.fromEntries(fields.map((field) => [field.name, field.secret ? '' : (field.value ?? '')]));
}

// The fields that changed. An emptied field that is not secret clears its saved value.
function changedValues(fields: IntegrationField[], draft: Record<string, string>): FieldValues {
  const changed: FieldValues = {};
  for (const field of fields) {
    const value = (draft[field.name] ?? '').trim();
    const isCleared = !value && !field.secret && field.set;
    const isNew = value && (field.secret || value !== field.value);
    if (isCleared) changed[field.name] = null;
    else if (isNew) changed[field.name] = value;
  }
  return changed;
}
