// Registers an app: a name, the provider, and a manifest from a repository or typed here.
import { type FormEvent, useState } from 'react';
import { BusyIcon, Button, cx, Field, FormActions, Input } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import { ManifestInput, readManifest } from './manifest';
import { firstConfigured, ProviderField, useProviders } from './providers';
import { DEFAULT_MANIFEST_PATH, NAME_PATTERN, REPO_PATTERN } from './shared';
import { type AppSource, useSaveApp } from './use-apps';

type Source = 'repo' | 'inline';

const SOURCES: { id: Source; title: string; text: string }[] = [
  { id: 'repo', title: 'From repository', text: 'Read platform.app.yaml at each deploy, reviewed like code.' },
  { id: 'inline', title: 'Inline manifest', text: 'Keep the manifest here and edit it in the dashboard.' },
];

type AppDraft = { name: string; source: Source; repo: string; path: string; manifestText: string };

const EMPTY_APP: AppDraft = { name: '', source: 'repo', repo: '', path: DEFAULT_MANIFEST_PATH, manifestText: '' };

// existing holds the names of the apps of the org.
export function RegisterApp({
  prefix,
  existing,
  onRegistered,
  onCancel,
}: {
  prefix: string;
  existing: string[];
  onRegistered: (name: string) => void;
  onCancel: () => void;
}) {
  const { draft, setDraft, set } = useDraft<AppDraft>(EMPTY_APP);
  const { name, repo } = draft;
  const providers = useProviders(prefix).data;
  const [chosenProvider, setChosenProvider] = useState<string | null>(null);
  const provider = chosenProvider ?? firstConfigured(providers);
  const register = useSaveApp(prefix, name, () => onRegistered(name));
  const source = buildSource(draft);
  const isTaken = existing.includes(name);
  const canRegister = source !== null && NAME_PATTERN.test(name) && !isTaken;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (canRegister) register.mutate({ provider, ...source });
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <NameField prefix={prefix} name={name} provider={provider} onChange={(value) => setDraft({ ...draft, name: value })} />
      <ProviderField prefix={prefix} providers={providers} value={provider} onChange={setChosenProvider} hint="" />
      <SourceChoice value={draft.source} onChange={(value) => setDraft({ ...draft, source: value })} />
      {draft.source === 'repo' ? (
        <div className="grid gap-5 sm:grid-cols-2">
          <RepoField repo={repo} onChange={(value) => setDraft({ ...draft, repo: value })} />
          <Field label="Manifest path">
            <Input value={draft.path} onChange={set('path')} className="font-mono" required />
          </Field>
        </div>
      ) : (
        <ManifestInput value={draft.manifestText} onChange={(manifestText) => setDraft({ ...draft, manifestText })} />
      )}
      <FormActions error={isTaken ? `An app named ${name} exists.` : register.error}>
        <Button variant="primary" disabled={!canRegister || register.isPending}>
          <BusyIcon isBusy={register.isPending} />
          Register app
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

function NameField({ prefix, name, provider, onChange }: { prefix: string; name: string; provider: string; onChange: (name: string) => void }) {
  const isValid = !name || NAME_PATTERN.test(name);
  return (
    <Field
      label="Name"
      hint={
        isValid
          ? `Lowercase letters, digits and dashes. ${hostedNameText(prefix, name || '<name>', provider)}`
          : 'Use lowercase letters, digits and dashes, starting with a letter or digit, with no two dashes in a row.'
      }
    >
      <Input value={name} onChange={(event) => onChange(event.target.value.trim())} placeholder="club-bot" aria-invalid={!isValid} required autoFocus />
    </Field>
  );
}

// The name that the pod or the container gets on the provider.
const hostedNameText = (prefix: string, name: string, provider: string) =>
  provider === 'server' ? `The container is named app-${prefix}--${name}.` : `The pod is named ${prefix}-${name}.`;

function RepoField({ repo, onChange }: { repo: string; onChange: (repo: string) => void }) {
  const isValid = !repo || REPO_PATTERN.test(repo);
  return (
    <Field label="Repository" hint={isValid ? 'owner/name. Private repos need GitHub on Integrations.' : 'Use the form owner/name.'}>
      <Input
        value={repo}
        onChange={(event) => onChange(event.target.value.trim())}
        placeholder="example-club/club-bot"
        aria-invalid={!isValid}
        required
      />
    </Field>
  );
}

function SourceChoice({ value, onChange }: { value: Source; onChange: (source: Source) => void }) {
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-medium">Manifest source</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {SOURCES.map((source) => (
          <label
            key={source.id}
            className={cx(
              'flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 text-sm transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring',
              value === source.id ? 'border-fg/40 bg-panel-2' : 'border-line hover:bg-panel-2/50',
            )}
          >
            <input
              type="radio"
              name="manifest-source"
              className="mt-0.5 size-4 accent-current"
              checked={value === source.id}
              onChange={() => onChange(source.id)}
            />
            <span className="min-w-0">
              <span className="block font-medium">{source.title}</span>
              <span className="mt-0.5 block text-xs text-muted">{source.text}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

// null until the repository or the manifest is complete.
function buildSource({ source, repo, path, manifestText }: AppDraft): AppSource | null {
  if (source === 'repo') return REPO_PATTERN.test(repo) && path.trim() ? { repo, manifest_path: path.trim() } : null;
  const { manifest } = readManifest(manifestText);
  return manifest ? { manifest } : null;
}
