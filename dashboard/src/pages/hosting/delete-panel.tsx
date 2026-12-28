// Deletes an app and its history. The officer types the name first.
import { Trash2 } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Button, Field, FormActions, Input, Mono } from '../../components/ui';
import type { App } from '../../lib/types';
import { providerTitle, useProviders } from './providers';
import { useDeleteApp } from './use-apps';

export function DeletePanel({
  prefix,
  app,
  onCancel,
  onDeleted,
}: {
  prefix: string;
  app: App;
  onCancel: () => void;
  onDeleted: (podId: string | null) => void;
}) {
  const host = providerTitle(useProviders(prefix).data, app.provider);
  const [typed, setTyped] = useState('');
  const remove = useDeleteApp(prefix, app.name, onDeleted);
  const isConfirmed = typed === app.name;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (isConfirmed) remove.mutate();
  };
  return (
    <form className="space-y-4 rounded-lg border border-bad/30 bg-bad/5 p-4" onSubmit={submit}>
      <div className="space-y-1 text-sm text-pretty">
        <p className="font-medium">Delete {app.name} and its deployment history?</p>
        <p className="text-muted">
          <PodAfterDelete app={app} host={host} />
        </p>
      </div>
      <Field label={`Type ${app.name} to confirm`}>
        <Input value={typed} onChange={(event) => setTyped(event.target.value)} className="font-mono" autoComplete="off" autoFocus />
      </Field>
      <FormActions error={remove.error}>
        <Button variant="danger" disabled={!isConfirmed || remove.isPending}>
          <Trash2 className="size-4" /> Delete app
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

// What happens to the thing the app runs in. RunPod keeps the pod, This server removes the container.
function PodAfterDelete({ app, host }: { app: App; host: string }) {
  if (!app.pod_id) return <>The app has no pod, so nothing runs on {host}.</>;
  if (app.provider === 'server') {
    return (
      <>
        The container <Mono className="text-fg">{app.pod_id}</Mono> stops and is removed. Its data folders stay on the server.
      </>
    );
  }
  return (
    <>
      The pod <Mono className="text-fg">{app.pod_id}</Mono> is not deleted. It keeps running and billing until you terminate it on{' '}
      {host}.
    </>
  );
}
