// The org's default pod image. Empty uses the deployment default from .env.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { BusyIcon, Button, Dialog, ErrorNote, Field, FormActions, Input, Spinner } from '../../components/ui';
import { send } from '../../lib/api';
import { type GodfatherSettings, godfatherPath, useGodfatherSettings } from './shared';

export function GodfatherSettingsDialog({ prefix, onClose }: { prefix: string; onClose: () => void }) {
  const { data: saved, error } = useGodfatherSettings(prefix);
  return (
    <Dialog open onClose={onClose} title="Pod settings">
      {saved ? <SettingsForm prefix={prefix} saved={saved} onClose={onClose} /> : null}
      {!saved && error ? <ErrorNote error={error} /> : null}
      {!saved && !error ? <Spinner className="size-4" /> : null}
    </Dialog>
  );
}

function SettingsForm({ prefix, saved, onClose }: { prefix: string; saved: GodfatherSettings; onClose: () => void }) {
  const client = useQueryClient();
  const [image, setImage] = useState(saved.pod_image ?? '');
  const save = useMutation({
    mutationFn: () => send<{ settings: GodfatherSettings }>(`${godfatherPath(prefix)}/settings`, 'PUT', { pod_image: image.trim() || null }),
    onSuccess: (body) => {
      client.setQueryData(['godfather', prefix, 'settings'], body.settings);
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="Default pod image" hint={`It must implement the pod contract. Leave empty for the deployment default, ${saved.deployment_pod_image}.`}>
        <Input value={image} onChange={(event) => setImage(event.target.value)} placeholder={saved.deployment_pod_image} className="font-mono text-xs" maxLength={200} />
      </Field>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={save.isPending}>
          <BusyIcon isBusy={save.isPending} />
          Save
        </Button>
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}
