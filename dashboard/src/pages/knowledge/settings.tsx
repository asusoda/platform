// How the org indexes and searches its knowledge: passage size, search mode and limits.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw, RotateCcw } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Link } from 'react-router';
import {
  Badge,
  BusyIcon,
  Button,
  CheckOption,
  ErrorNote,
  Field,
  FormActions,
  Input,
  Select,
  SkeletonRows,
  Spinner,
} from '../../components/ui';
import { api, send } from '../../lib/api';
import { type Form, useDraft } from '../../lib/draft';
import type { EmbeddingStatus, KnowledgeMode, KnowledgeSettings, KnowledgeTuning } from '../../lib/types';
import { knowledgePath } from './shared';

type NumberKey = Exclude<keyof KnowledgeTuning, 'mode'>;

// Limits from modules/knowledge/settings.py.
const LIMITS: Record<NumberKey, { min: number; max: number }> = {
  chunk_chars: { min: 100, max: 4000 },
  chunk_overlap: { min: 0, max: 2000 },
  top_k: { min: 1, max: 50 },
  window: { min: 0, max: 5 },
  max_distance: { min: 0.05, max: 2 },
  rrf_k: { min: 1, max: 200 },
};
const NUMBER_KEYS = Object.keys(LIMITS) as NumberKey[];

const MODES: { value: KnowledgeMode; label: string }[] = [
  { value: 'hybrid', label: 'Hybrid: vectors and text, fused' },
  { value: 'text', label: 'Text only: word match' },
  { value: 'vector', label: 'Vectors only: meaning match' },
];

export function KnowledgeSettingsForm({ prefix, onDone }: { prefix: string; onDone: (message: string | null) => void }) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['knowledge', prefix, 'settings'],
    queryFn: () => api<KnowledgeSettings>(`${knowledgePath(prefix)}/settings`),
  });
  const onSaved = (saved: KnowledgeSettings, reindexed: boolean) => {
    client.setQueryData(['knowledge', prefix, 'settings'], saved);
    onDone(reindexed ? 'Saved. A job is crawling every crawled source again with the new passage size.' : 'Saved.');
  };
  if (query.data) return <SettingsForm prefix={prefix} data={query.data} onSaved={onSaved} onCancel={() => onDone(null)} />;
  if (query.error) return <ErrorNote error={query.error} />;
  return <SkeletonRows />;
}

// The values as text, so a number field can be empty while the officer types.
type SettingsDraft = Record<keyof KnowledgeTuning, string>;

function SettingsForm({
  prefix,
  data,
  onSaved,
  onCancel,
}: {
  prefix: string;
  data: KnowledgeSettings;
  onSaved: (saved: KnowledgeSettings, reindexed: boolean) => void;
  onCancel: () => void;
}) {
  const form = useDraft<SettingsDraft>(toDraft(data.settings));
  const { draft, setDraft } = form;
  const [reindex, setReindex] = useState(false);
  const isReady = NUMBER_KEYS.every((key) => isValid(key, draft[key])) && isOverlapValid(draft);
  const isResized =
    draft.chunk_chars !== String(data.settings.chunk_chars) || draft.chunk_overlap !== String(data.settings.chunk_overlap);

  const save = useMutation({
    mutationFn: async () => {
      const saved = await send<KnowledgeSettings>(`${knowledgePath(prefix)}/settings`, 'PUT', buildTuning(draft));
      if (reindex) await send(`${knowledgePath(prefix)}/reindex`, 'POST');
      return saved;
    },
    onSuccess: (saved) => onSaved(saved, reindex),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (isReady) save.mutate();
  };
  return (
    <form className="space-y-6" onSubmit={submit}>
      <section className="space-y-4">
        <h3 className="text-sm font-medium">Index</h3>
        <IndexFields form={form} defaults={data.defaults} />
        {isResized ? <CheckOption checked={reindex} onChange={setReindex} title="Crawl every crawled source again now" /> : null}
      </section>
      <section className="space-y-4 border-t border-line pt-5">
        <Embeddings prefix={prefix} embeddings={data.embeddings} />
        <SearchFields form={form} defaults={data.defaults} />
      </section>

      <FormActions error={save.error}>
        <Button variant="primary" disabled={!isReady || save.isPending}>
          <SaveIcon isPending={save.isPending} reindex={reindex} />
          {reindex ? 'Save and reindex' : 'Save'}
        </Button>
        <Button type="button" variant="ghost" onClick={() => setDraft(toDraft(data.defaults))}>
          <RotateCcw className="size-4" /> Defaults
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

type FieldsProps = { form: Form<SettingsDraft>; defaults: KnowledgeTuning };

function IndexFields({ form, defaults }: FieldsProps) {
  return (
    <>
      <div className="grid gap-5 sm:grid-cols-2">
        <NumberField
          form={form}
          defaults={defaults}
          name="chunk_chars"
          label="Passage size (characters)"
          hint="Longer passages give more context per hit and fewer hits."
          step={50}
        />
        <NumberField
          form={form}
          defaults={defaults}
          name="chunk_overlap"
          label="Overlap (characters)"
          hint="Text repeated from the end of the passage before."
          step={25}
        />
      </div>
      {isOverlapValid(form.draft) ? null : <p className="text-xs text-bad">Overlap must be at most half the passage size.</p>}
      <p className="text-xs text-muted">A new size applies the next time a source is indexed.</p>
    </>
  );
}

function SearchFields({ form, defaults }: FieldsProps) {
  const shared = { form, defaults };
  return (
    <>
      <Field label="Mode" hint="Hybrid finds exact words and paraphrases.">
        <Select value={form.draft.mode} onChange={form.set('mode')}>
          {MODES.map((mode) => (
            <option key={mode.value} value={mode.value}>
              {mode.label}
            </option>
          ))}
        </Select>
      </Field>
      <div className="grid gap-5 sm:grid-cols-2">
        <NumberField {...shared} name="top_k" label="Results per search" hint="Used when the caller sends no top_k." />
        <NumberField {...shared} name="window" label="Neighbor passages" hint="Passages added on each side of a hit, for context." />
        <NumberField {...shared} name="max_distance" label="Vector distance limit" hint="Cosine distance. Lower is stricter." step={0.05} />
        <NumberField {...shared} name="rrf_k" label="Fusion constant (k)" hint="Higher gives lower-ranked hits more weight." />
      </div>
    </>
  );
}

function NumberField({
  form: { draft, set },
  defaults,
  name,
  label,
  hint,
  step = 1,
}: FieldsProps & { name: NumberKey; label: string; hint: string; step?: number }) {
  const { min, max } = LIMITS[name];
  const isOk = isValid(name, draft[name]);
  return (
    <Field label={label} hint={isOk ? `${hint} Default ${defaults[name]}.` : `From ${min} to ${max}.`}>
      <Input type="number" min={min} max={max} step={step} value={draft[name]} onChange={set(name)} aria-invalid={!isOk} />
    </Field>
  );
}

// Which embedding service the org uses, or what search does without one.
function Embeddings({ prefix, embeddings }: { prefix: string; embeddings: KnowledgeSettings['embeddings'] }) {
  return (
    <>
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-medium">Search</h3>
        {embeddings.configured ? (
          <Badge tone="ok">embeddings: {embeddings.model}</Badge>
        ) : (
          <Badge tone="warn">no embedding service</Badge>
        )}
      </div>
      {embeddings.configured && embeddings.status ? <EmbeddingRow prefix={prefix} status={embeddings.status} /> : null}
      {embeddings.configured ? null : (
        <p className="text-xs text-pretty text-muted">
          Without an embedding service, every mode searches on text only. Connect one in{' '}
          <Link to={`/${prefix}/explore?tab=integrations`} className="text-accent hover:underline">
            Integrations &gt; Embeddings
          </Link>
          .
        </p>
      )}
    </>
  );
}

// How many passages are on the current embedding model, and a button that embeds the rest from their stored text.
function EmbeddingRow({ prefix, status }: { prefix: string; status: EmbeddingStatus }) {
  const embed = useMutation({ mutationFn: () => send(`${knowledgePath(prefix)}/reembed`, 'POST') });
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-md border border-line px-3 py-2.5 text-xs">
      <span className="min-w-0 flex-1 text-pretty text-muted">
        {status.stale
          ? `${status.embedded} of ${status.passages} passages use ${status.model}. Text search still finds the other ${status.stale}.`
          : `All ${status.passages} passages use ${status.model}.`}
      </span>
      {status.stale && embed.isSuccess ? <span className="text-ok">Embedding in the background.</span> : null}
      {status.stale && !embed.isSuccess ? (
        <Button type="button" disabled={embed.isPending} onClick={() => embed.mutate()}>
          <BusyIcon isBusy={embed.isPending} icon={RefreshCw} className="size-3.5" /> Embed {status.stale}
        </Button>
      ) : null}
      {embed.error ? <ErrorNote error={embed.error} /> : null}
    </div>
  );
}

function SaveIcon({ isPending, reindex }: { isPending: boolean; reindex: boolean }) {
  if (isPending) return <Spinner className="size-3.5" />;
  return reindex ? <RefreshCw className="size-4" /> : null;
}

function toDraft(tuning: KnowledgeTuning): SettingsDraft {
  return Object.fromEntries(Object.entries(tuning).map(([key, value]) => [key, String(value)])) as SettingsDraft;
}

function buildTuning(draft: SettingsDraft): KnowledgeTuning {
  const numbers = Object.fromEntries(NUMBER_KEYS.map((key) => [key, Number(draft[key])]));
  return { mode: draft.mode, ...numbers } as KnowledgeTuning;
}

function isValid(key: NumberKey, text: string): boolean {
  const { min, max } = LIMITS[key];
  const value = Number(text);
  if (text === '' || !Number.isFinite(value) || value < min || value > max) return false;
  return key === 'max_distance' || Number.isInteger(value);
}

// overlap = how much of the last chunk is repeated in the next one. more than half and we would mostly store the
// same text twice.
function isOverlapValid(draft: SettingsDraft): boolean {
  return Number(draft.chunk_overlap) <= Math.floor(Number(draft.chunk_chars) / 2);
}
