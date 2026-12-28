// The form to add a destination, or to change one. When it changes one, an empty URL keeps the saved URL.
import type { FormEvent } from 'react';
import { Button, CheckOption, Field, FormActions, Input, Select } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import type { AlertList, Destination } from '../../lib/types';
import { type DestinationRequest, useSaveDestination } from './use-alerts';

type DestinationDraft = { name: string; kind: string; url: string; events: string[] };
type FormProps = { prefix: string; list: AlertList; destination: Destination | null; onDone: () => void };

export function DestinationForm({ prefix, list, destination, onDone }: FormProps) {
  const { draft, setDraft, set } = useDraft<DestinationDraft>({
    name: destination?.name ?? '',
    kind: destination?.kind ?? list.kinds[0]?.key ?? 'discord',
    url: '',
    events: destination?.events ?? ['errors'],
  });
  const save = useSaveDestination(prefix, destination, onDone);
  const kind = list.kinds.find((kind) => kind.key === draft.kind);
  const toggleEvent = (key: string, isOn: boolean) =>
    setDraft({ ...draft, events: isOn ? [...draft.events, key] : draft.events.filter((event) => event !== key) });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(buildDestination(draft, destination === null));
  };
  return (
    <form className="grid gap-5" onSubmit={submit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Name">
          <Input value={draft.name} onChange={set('name')} placeholder="Officer channel" required />
        </Field>
        <Field label="Service">
          <Select value={draft.kind} onChange={set('kind')} disabled={destination !== null}>
            {list.kinds.map((kind) => (
              <option key={kind.key} value={kind.key}>
                {kind.label}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label={`${kind?.label ?? 'Destination'} webhook URL`} hint="Never shown again after you save.">
        <Input
          type="url"
          value={draft.url}
          onChange={set('url')}
          placeholder={destination ? 'Saved. Paste a new URL to replace it.' : kind?.example}
          required={destination === null}
        />
      </Field>
      <fieldset className="grid gap-2">
        <legend className="mb-2 text-sm font-medium">Events</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {list.events.map((event) => (
            <CheckOption
              key={event.key}
              checked={draft.events.includes(event.key)}
              onChange={(isOn) => toggleEvent(event.key, isOn)}
              title={event.label}
            >
              {event.description}
            </CheckOption>
          ))}
        </div>
      </fieldset>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={save.isPending}>
          {destination ? 'Save' : 'Add destination'}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

function buildDestination(draft: DestinationDraft, isNew: boolean): DestinationRequest {
  const request: DestinationRequest = { name: draft.name, events: draft.events };
  if (draft.url.trim()) request.url = draft.url.trim();
  if (isNew) request.kind = draft.kind;
  return request;
}
