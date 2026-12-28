// The forms of the shared app dialogs: register an app, deploy a tag, set a secret.
import { Rocket } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Button, Field, FormActions, Input, Textarea } from '../../../components/ui';
import { useDraft } from '../../../lib/draft';
import type { SharedAppAdmin } from '../../../lib/types';
import { useDeployApp, useRegisterApp, useSaveAppSecret } from './use-shared-apps';

export function RegisterForm({ onDone }: { onDone: () => void }) {
  const { draft, set, setTrimmed } = useDraft({ name: '', manifest: '' });
  const register = useRegisterApp(onDone);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    register.mutate(draft);
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="Name" hint="Lowercase letters, digits and dashes. The container is shared-<name>.">
        <Input value={draft.name} onChange={setTrimmed('name')} placeholder="vault" required autoFocus />
      </Field>
      <Field label="Manifest (JSON)" hint="A This server manifest.">
        <Textarea rows={10} className="font-mono text-xs" value={draft.manifest} onChange={set('manifest')} required />
      </Field>
      <FormActions error={register.error}>
        <Button variant="primary" disabled={!draft.name || !draft.manifest || register.isPending}>
          Save
        </Button>
      </FormActions>
    </form>
  );
}

export function DeployForm({ app, onDone }: { app: SharedAppAdmin; onDone: () => void }) {
  const [tag, setTag] = useState(app.current_tag ?? '');
  const deploy = useDeployApp(app, onDone);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    deploy.mutate(tag);
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="Tag" hint={`Of ${app.manifest.image}`}>
        <Input value={tag} onChange={(event) => setTag(event.target.value.trim())} className="font-mono" required autoFocus />
      </Field>
      <FormActions error={deploy.error}>
        <Button variant="primary" disabled={!tag || deploy.isPending}>
          <Rocket className="size-4" /> Deploy
        </Button>
      </FormActions>
    </form>
  );
}

export function SecretForm({ app, onDone }: { app: SharedAppAdmin; onDone: () => void }) {
  const { draft, setDraft, set } = useDraft({ key: '', value: '' });
  const save = useSaveAppSecret(app, onDone);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(draft);
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="Env name" hint="Such as ADMIN_TOKEN. The manifest's secret_env names it.">
        <Input
          value={draft.key}
          onChange={(event) => setDraft({ ...draft, key: event.target.value.trim().toUpperCase() })}
          className="font-mono"
          required
          autoFocus
        />
      </Field>
      <Field label="Value" hint="Encrypted. Never shown again.">
        <Input type="password" value={draft.value} onChange={set('value')} autoComplete="off" required />
      </Field>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!draft.key || !draft.value || save.isPending}>
          Save
        </Button>
      </FormActions>
    </form>
  );
}
