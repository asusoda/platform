// The new feed form of one kind. An officer starts from a feed that a submodule offers, or from a blank one.
import { type FormEvent, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { Button, Field, FormActions, Input, Select } from '../../components/ui';
import { type Form, useDraft } from '../../lib/draft';
import type { FeedPreset } from '../../lib/types';
import { useAlerts } from '../alerts/use-alerts';
import { type FeedKind, type FeedRequest, useCreateFeed, useFeedPresets, useFeeds } from './use-feeds';

type FeedDraft = { key: string; repo: string; label: string; destination: string; every: string };
const EMPTY: FeedDraft = { key: '', repo: '', label: 'Internship', destination: '', every: '3' };

// initial is the submodule/key of a feed to start from, from the Add of a submodule on Explore.
export function NewFeed({ prefix, kind, initial, onDone }: { prefix: string; kind: FeedKind; initial?: string | null; onDone: () => void }) {
  const form = useDraft<FeedDraft>(EMPTY);
  const { draft, set } = form;
  const start = usePresetChoice({ prefix, kind, initial, form });
  const feeds = useFeeds(prefix);
  const create = useCreateFeed(prefix, onDone);
  const isTaken = Boolean(draft.key) && (feeds.data ?? []).some((feed) => feed.key === draft.key);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (feeds.isSuccess && !isTaken) create.mutate({ key: draft.key, request: buildFeed(kind, draft, start.preset) });
  };
  return (
    <form className="grid gap-5 sm:grid-cols-2" onSubmit={submit}>
      {start.choices.length ? (
        <div className="sm:col-span-2">
          <Field label="Start from">
            <Select value={start.preset ? presetId(start.preset) : ''} onChange={(event) => start.pick(event.target.value)}>
              <option value="">A blank feed</option>
              {start.choices.map((choice) => (
                <option key={presetId(choice)} value={presetId(choice)}>
                  {choice.title} ({choice.submodule_title})
                </option>
              ))}
            </Select>
          </Field>
        </div>
      ) : null}
      <Field label="Key" hint="Lowercase letters, digits and dashes">
        <Input value={draft.key} onChange={set('key')} placeholder={kind === 'github_jobs' ? 'internships' : 'hackathons'} required />
      </Field>
      {kind === 'github_jobs' ? (
        <>
          <Field label="Repository" hint="owner/name">
            <Input value={draft.repo} onChange={set('repo')} placeholder="vanshb03/Summer2026-Internships" required />
          </Field>
          <Field label="Label" hint="Word in each post title">
            <Input value={draft.label} onChange={set('label')} />
          </Field>
        </>
      ) : null}
      <DestinationField prefix={prefix} form={form} />
      <Field label="Every (hours)">
        <Input type="number" min={1} max={168} value={draft.every} onChange={set('every')} />
      </Field>
      <div className="sm:col-span-2">
        <FormActions error={feeds.error ?? (isTaken ? `A feed named ${draft.key} exists.` : create.error)}>
          <Button variant="primary" disabled={create.isPending || !feeds.isSuccess || !draft.destination || isTaken}>
            Create feed
          </Button>
          <Button type="button" variant="ghost" onClick={onDone}>
            Cancel
          </Button>
        </FormActions>
      </div>
    </form>
  );
}

// A feed posts to a Discord destination of Alerts. With none yet, a link to Alerts stands in for the field.
function DestinationField({ prefix, form }: { prefix: string; form: Form<FeedDraft> }) {
  const alerts = useAlerts(prefix);
  const destinations = (alerts.data?.webhooks ?? []).filter((destination) => destination.kind === 'discord');
  return (
    <Field label="Destination">
      {alerts.data && !destinations.length ? (
        <Link to={`/${prefix}/alerts`} className="flex h-9 items-center text-sm text-accent hover:underline">
          Add a Discord destination on Alerts
        </Link>
      ) : (
        <Select value={form.draft.destination} onChange={form.set('destination')} required>
          <option value="">Pick a channel</option>
          {destinations.map((destination) => (
            <option key={destination.id} value={destination.id}>
              {destination.name}
            </option>
          ))}
        </Select>
      )}
    </Field>
  );
}

type PresetChoice = { prefix: string; kind: FeedKind; initial?: string | null; form: Form<FeedDraft> };

// The feeds that the submodules offer and the org does not have, and the one that the form starts from.
function usePresetChoice({ prefix, kind, initial, form }: PresetChoice) {
  const [preset, setPreset] = useState<FeedPreset | null>(null);
  const presets = useFeedPresets(prefix);
  const choices = (presets.data ?? []).filter((choice) => !choice.added && choice.kind === kind);
  const pick = (id: string) => {
    const chosen = choices.find((choice) => presetId(choice) === id) ?? null;
    setPreset(chosen);
    form.setDraft({ ...(chosen ? toDraft(chosen) : EMPTY), destination: form.draft.destination });
  };
  // The feed from Explore fills the form once, when the feeds of the submodules load.
  const isApplied = useRef(false);
  useEffect(() => {
    if (!presets.data || !initial || isApplied.current) return;
    isApplied.current = true;
    pick(initial);
  });
  return { choices, preset, pick };
}

const presetId = (preset: FeedPreset) => `${preset.submodule}/${preset.key}`;

const toDraft = (preset: FeedPreset): FeedDraft => ({
  key: preset.key,
  repo: String(preset.config.repo ?? ''),
  label: String(preset.config.label ?? 'Job'),
  destination: '',
  every: String(preset.every_hours),
});

const buildFeed = (kind: FeedKind, draft: FeedDraft, preset: FeedPreset | null): FeedRequest => ({
  kind,
  destination_id: Number(draft.destination),
  every_hours: Number(draft.every),
  config: { ...preset?.config, ...(kind === 'github_jobs' ? { repo: draft.repo, label: draft.label } : {}) },
});
