// Deletes a pod, after the officer types its name.
import { Trash2 } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { BusyIcon, Button, Dialog, Field, FormActions, Input } from '../../components/ui';
import type { Pod } from '../../lib/types';
import { providerTitle, useProviders } from '../hosting/providers';
import { usePodAction } from './shared';

export function TerminateDialog({ prefix, pod, onClose }: { prefix: string; pod: Pod; onClose: () => void }) {
  const [typed, setTyped] = useState('');
  const action = usePodAction(prefix, pod.id);
  const providers = useProviders(prefix);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    action.mutate('terminate', { onSuccess: onClose });
  };
  return (
    <Dialog open onClose={onClose} title={`Terminate ${pod.name}`}>
      <form className="space-y-5" onSubmit={submit}>
        <div className="rounded-lg border border-bad/30 bg-bad/10 p-3 text-sm text-pretty">
          This deletes the pod on {providerTitle(providers.data, pod.provider)} with its volume and every file on it, and removes its sessions. It cannot be
          undone.
        </div>
        <Field label={`Type ${pod.name} to confirm`}>
          <Input value={typed} onChange={(event) => setTyped(event.target.value)} autoComplete="off" spellCheck={false} />
        </Field>
        <FormActions error={action.error}>
          <Button
            variant="danger"
            disabled={typed !== pod.name || action.isPending}
            className="border-bad! bg-bad! text-white! hover:opacity-85"
          >
            <BusyIcon isBusy={action.isPending} icon={Trash2} />
            Terminate pod
          </Button>
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        </FormActions>
      </form>
    </Dialog>
  );
}
