// The form that adds or edits a crawl, and the one that runs a crawl now.
import { useMutation } from '@tanstack/react-query';
import { Play } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { BusyIcon, Button, CheckOption, Field, FormActions, Input } from '../../components/ui';
import { send } from '../../lib/api';
import { type Form, useDraft } from '../../lib/draft';
import { keyPath } from '../../lib/format';
import type { KnowledgeSource } from '../../lib/types';
import { CategorySuggestions, knowledgePath, useRefreshKnowledge } from './shared';

// Limits from modules/knowledge (KEY_PATTERN and crawl.MAX_EVERY_HOURS).
const KEY_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:/-]{0,254}$/;
const MAX_EVERY_HOURS = 24 * 30;
const URL_PATTERN = /^https?:\/\/\S+$/;

// The full body PUT /knowledge/crawls/<key> takes, from a source.
export function crawlBody(source: KnowledgeSource, changes: { enabled?: boolean } = {}) {
  return {
    url: source.url,
    category: source.category,
    title: source.title ?? undefined,
    fetch_every_hours: source.crawl?.fetch_every_hours ?? 24,
    public: source.public,
    enabled: source.crawl?.enabled ?? true,
    ...changes,
  };
}

type CrawlDraft = { key: string; url: string; category: string; title: string; everyHours: string; public: boolean };

function toDraft(source: KnowledgeSource | null): CrawlDraft {
  return {
    key: source?.key ?? '',
    url: source?.url ?? '',
    category: source?.category ?? '',
    title: source?.title ?? '',
    everyHours: String(source?.crawl?.fetch_every_hours ?? 24),
    public: source?.public ?? false,
  };
}

// Which fields hold a value that the API takes. An empty key or URL is not an error yet, but the form cannot be sent.
function checkDraft(draft: CrawlDraft) {
  const hours = Number(draft.everyHours);
  const isKeyValid = KEY_PATTERN.test(draft.key);
  const isUrlValid = URL_PATTERN.test(draft.url);
  const isHoursValid = Number.isInteger(hours) && hours >= 1 && hours <= MAX_EVERY_HOURS;
  return {
    badKey: Boolean(draft.key) && !isKeyValid,
    badUrl: Boolean(draft.url) && !isUrlValid,
    badHours: !isHoursValid,
    isReady: isKeyValid && isUrlValid && isHoursValid && Boolean(draft.category.trim()),
  };
}

type DraftCheck = ReturnType<typeof checkDraft>;

export function CrawlForm({
  prefix,
  source,
  categories,
  canPublish,
  onDone,
}: {
  prefix: string;
  source: KnowledgeSource | null;
  categories: string[];
  canPublish: boolean;
  onDone: () => void;
}) {
  const refresh = useRefreshKnowledge(prefix);
  const form = useDraft<CrawlDraft>(toDraft(source));
  const { draft, setDraft } = form;
  const check = checkDraft(draft);
  const save = useMutation({
    mutationFn: () =>
      send<KnowledgeSource>(`${knowledgePath(prefix)}/crawls/${keyPath(draft.key)}`, 'PUT', {
        url: draft.url,
        category: draft.category.trim(),
        title: draft.title.trim() || undefined,
        fetch_every_hours: Number(draft.everyHours),
        public: draft.public,
        enabled: source?.crawl?.enabled ?? true,
      }),
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (check.isReady) save.mutate();
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <CrawlFields form={form} check={check} isNew={!source} />
      <CategorySuggestions id="knowledge-categories" categories={categories} />
      {canPublish || draft.public ? (
        <CheckOption checked={draft.public} onChange={(isPublic) => setDraft({ ...draft, public: isPublic })} title="Public">
          The agents of every org can search a public source.
        </CheckOption>
      ) : null}
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!check.isReady || save.isPending}>
          <BusyIcon isBusy={save.isPending} />
          {source ? 'Save crawl' : 'Add crawl'}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

function CrawlFields({ form: { draft, setTrimmed, set }, check, isNew }: { form: Form<CrawlDraft>; check: DraftCheck; isNew: boolean }) {
  let keyHint = 'Letters, digits and . _ : / -, for example club/faq.';
  if (!isNew) keyHint = 'The key names the source and cannot change.';
  else if (check.badKey) keyHint = 'Start with a letter or digit; use only letters, digits and . _ : / -';
  const urlHint = check.badUrl ? 'Must start with http:// or https://' : 'A public page. The crawler reads its main text.';
  const hoursHint = check.badHours ? `Must be a whole number from 1 to ${MAX_EVERY_HOURS}.` : `From 1 to ${MAX_EVERY_HOURS} (30 days).`;
  return (
    <div className="grid gap-5 sm:grid-cols-2">
      <Field label="Key" hint={keyHint}>
        <Input
          value={draft.key}
          onChange={set('key')}
          placeholder="club/faq"
          className="font-mono"
          readOnly={!isNew}
          aria-invalid={check.badKey}
          required
          autoFocus={isNew}
        />
      </Field>
      <Field label="Category" hint="Agents can search one category at a time.">
        <Input value={draft.category} onChange={set('category')} placeholder="club" list="knowledge-categories" required />
      </Field>
      <div className="sm:col-span-2">
        <Field label="URL" hint={urlHint}>
          <Input
            type="url"
            value={draft.url}
            onChange={setTrimmed('url')}
            placeholder="https://example.org/faq"
            aria-invalid={check.badUrl}
            required
            autoFocus={!isNew}
          />
        </Field>
      </div>
      <Field label="Title (optional)" hint="Empty keeps the title read from the page.">
        <Input value={draft.title} onChange={set('title')} placeholder="Club FAQ" />
      </Field>
      <Field label="Fetch every (hours)" hint={hoursHint}>
        <Input
          type="number"
          min={1}
          max={MAX_EVERY_HOURS}
          step={1}
          value={draft.everyHours}
          onChange={set('everyHours')}
          aria-invalid={check.badHours}
        />
      </Field>
    </div>
  );
}

export function RunCrawl({ prefix, source, onDone }: { prefix: string; source: KnowledgeSource; onDone: (queued: boolean) => void }) {
  const [force, setForce] = useState(false);
  const run = useMutation({
    mutationFn: () => send(`${knowledgePath(prefix)}/crawls/${keyPath(source.key)}/run`, 'POST', { force }),
    onSuccess: () => onDone(true),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run.mutate();
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <p className="text-sm text-pretty text-muted">
        Fetches <span className="break-all text-fg">{source.url}</span> now. The result shows on the source when the job ends.
      </p>
      <CheckOption checked={force} onChange={setForce} title="Force">
        Index the page again even if it did not change, and accept a page with much less text than last time.
      </CheckOption>
      <FormActions error={run.error}>
        <Button variant="primary" disabled={run.isPending}>
          <BusyIcon isBusy={run.isPending} icon={Play} />
          Run now
        </Button>
        <Button type="button" variant="ghost" onClick={() => onDone(false)}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}
