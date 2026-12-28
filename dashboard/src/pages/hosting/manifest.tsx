// The manifest of an app: shown as JSON, edited here, or read again from its repository.
import { Pencil, RefreshCw } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { BusyIcon, Button, cx, ErrorNote, FormActions, Mono, Textarea, TextButton } from '../../components/ui';
import type { App, AppManifest } from '../../lib/types';
import { DEFAULT_MANIFEST_PATH, JsonBlock, Label, toPrettyJson } from './shared';
import { useSaveApp } from './use-apps';

const EXAMPLE_MANIFEST = {
  kind: 'bot',
  description: 'The club Discord bot',
  image: 'ghcr.io/example-club/club-bot',
  gpu: { id: 'NVIDIA RTX A5000', count: 1 },
  cloud: 'SECURE',
  disk: 50,
  ports: ['8080/http'],
  env: { MODE: 'prod' },
  secret_env: { DISCORD_TOKEN: 'app_club_bot_discord_token' },
  health: { port: 8080, path: '/health' },
};

const PLACEHOLDER_MANIFEST = { image: 'ghcr.io/org/app', memory: 2048, cpus: 2, health: { port: 8080, path: '/health' } };

export function ManifestSection({ prefix, app }: { prefix: string; app: App }) {
  const [isEditing, setIsEditing] = useState(false);
  if (app.repo) return <RepositoryManifest prefix={prefix} app={app} repo={app.repo} />;
  if (isEditing) return <ManifestForm prefix={prefix} app={app} onDone={() => setIsEditing(false)} />;
  return (
    <section>
      <Label
        action={
          <Button variant="ghost" onClick={() => setIsEditing(true)}>
            <Pencil className="size-3.5" /> Edit
          </Button>
        }
      >
        Manifest
      </Label>
      <JsonBlock value={app.manifest} />
    </section>
  );
}

function RepositoryManifest({ prefix, app, repo }: { prefix: string; app: App; repo: string }) {
  const readAgain = useSaveApp(prefix, app.name);
  return (
    <section>
      <Label
        action={
          <Button
            variant="ghost"
            onClick={() => readAgain.mutate({ repo, manifest_path: app.manifest_path })}
            disabled={readAgain.isPending}
            title="Read the manifest file from the default branch"
          >
            <BusyIcon isBusy={readAgain.isPending} icon={RefreshCw} className="size-3.5" /> Read again
          </Button>
        }
      >
        Manifest
      </Label>
      <JsonBlock value={app.manifest} />
      <p className="mt-2 text-xs text-muted">
        Read from <Mono className="text-fg">{app.manifest_path ?? DEFAULT_MANIFEST_PATH}</Mono> in {repo}. A deploy reads it again at its
        git ref; change it with a pull request.
      </p>
      {readAgain.error ? (
        <div className="mt-2">
          <ErrorNote error={readAgain.error} />
        </div>
      ) : null}
    </section>
  );
}

function ManifestForm({ prefix, app, onDone }: { prefix: string; app: App; onDone: () => void }) {
  const [text, setText] = useState(() => toPrettyJson(app.manifest));
  const { manifest } = readManifest(text);
  const save = useSaveApp(prefix, app.name, onDone);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (manifest) save.mutate({ manifest });
  };
  return (
    <section>
      <Label>Manifest</Label>
      <form className="space-y-4" onSubmit={submit}>
        <ManifestInput value={text} onChange={setText} />
        <p className="text-xs text-muted">Most fields apply at the next deploy, some only to a new pod.</p>
        <FormActions error={save.error}>
          <Button variant="primary" disabled={!manifest || save.isPending}>
            Save manifest
          </Button>
          <Button type="button" variant="ghost" onClick={onDone}>
            Cancel
          </Button>
        </FormActions>
      </form>
    </section>
  );
}

export function ManifestInput({ value, onChange }: { value: string; onChange: (manifest: string) => void }) {
  // An empty field shows what is required, not an error
  const problem = value.trim() ? readManifest(value).problem : undefined;
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor="manifest-json" className="text-sm font-medium">
          Manifest (JSON)
        </label>
        <TextButton onClick={() => onChange(toPrettyJson(EXAMPLE_MANIFEST))}>Insert example</TextButton>
      </div>
      <Textarea
        id="manifest-json"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        spellCheck={false}
        rows={14}
        className="font-mono text-xs leading-relaxed"
        placeholder={toPrettyJson(PLACEHOLDER_MANIFEST)}
        aria-invalid={Boolean(problem)}
        aria-describedby="manifest-hint"
      />
      <span id="manifest-hint" className={cx('block text-xs', problem ? 'text-bad' : 'text-muted')}>
        {problem ?? 'Required: image (no tag) and health. secret_env maps an env var to an org secret named app_...'}
      </span>
    </div>
  );
}

// Parses manifest JSON and checks the fields the server requires. The server checks the full schema.
export function readManifest(text: string): { manifest?: AppManifest; problem?: string } {
  if (!text.trim()) return { problem: 'Paste a manifest' };
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch (error) {
    return { problem: `Not valid JSON: ${error instanceof Error ? error.message : String(error)}` };
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) return { problem: 'The manifest must be a JSON object' };
  const manifest = value as AppManifest;
  const problem = manifestProblem(manifest);
  return problem ? { problem } : { manifest };
}

function manifestProblem({ image, health, ...rest }: AppManifest): string | null {
  if (typeof image !== 'string') return 'image is required, without a tag';
  if (/:[^/]*$/.test(image) || image.includes('@')) return 'image has no tag; the deploy gives the tag';
  if (!health || typeof health !== 'object') return 'health is required: {"port": 8080, "path": "/health"}';
  if ('gpu' in rest && 'cpu' in rest) return 'Give gpu or cpu, not both';
  return null;
}
