// The form that creates a pod. Each part of the form edits the same draft, and draft.ts turns it into the request.
import { useMutation } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { Button, Dialog, Field, FormActions, Input } from '../../../components/ui';
import { send } from '../../../lib/api';
import { type Form, useDraft } from '../../../lib/draft';
import { firstConfigured, ProviderField, providerTitle, useProviders } from '../../hosting/providers';
import { PublicSwitch } from '../access';
import { MemberSetupFields } from '../member-setup';
import { godfatherPath, useGodfatherSettings, useRefreshGodfather } from '../shared';
import { UsersEditor } from '../users-editor';
import { buildPodRequest, EMPTY_POD, envProblem, type PodDraft } from './draft';
import { EnvFields } from './env-fields';
import { HardwareFields } from './hardware';

export function NewPodDialog({ prefix, onClose }: { prefix: string; onClose: () => void }) {
  const form = useDraft<PodDraft>(EMPTY_POD);
  const { draft, setDraft } = form;
  const [chosenProvider, setChosenProvider] = useState<string | null>(null);
  const providers = useProviders(prefix);
  const provider = chosenProvider ?? firstConfigured(providers.data);
  // The hardware, cloud and volume fields follow the RunPod v2 API, so they show for RunPod only
  const isRunpod = provider === 'runpod';
  const isConnected = providers.data ? Boolean(providers.data.find((candidate) => candidate.name === provider)?.configured) : true;
  const problem = envProblem(draft.env);
  const create = useCreatePod(prefix, onClose);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!problem) create.mutate({ draft, provider });
  };
  return (
    <Dialog open onClose={onClose} wide title="New pod" description="The pod starts right away.">
      <form className="space-y-6" onSubmit={submit}>
        <ProviderField prefix={prefix} providers={providers.data} value={provider} onChange={setChosenProvider} hint="" />
        <NameFields prefix={prefix} form={form} />
        {isRunpod ? <HardwareFields prefix={prefix} form={form} /> : null}
        <StorageFields form={form} hasVolume={isRunpod} />
        <EnvFields rows={draft.env} problem={problem} onChange={(env) => setDraft({ ...draft, env })} />

        <fieldset className="space-y-3 border-t border-line pt-5">
          <legend className="text-sm font-medium">Member setup</legend>
          <p className="text-xs text-muted">Optional. Needs image 2.4.0 or later.</p>
          <MemberSetupFields value={draft.setup} onChange={(setup) => setDraft({ ...draft, setup })} />
        </fieldset>

        <div className="space-y-4 border-t border-line pt-5">
          <PublicSwitch checked={draft.isPublic} onChange={(isPublic) => setDraft({ ...draft, isPublic })} />
          <UsersEditor prefix={prefix} users={draft.users} onChange={(users) => setDraft({ ...draft, users })} />
        </div>

        <p className="rounded-lg border border-warn/30 bg-warn/10 p-3 text-xs text-pretty">
          {providerTitle(providers.data, provider)} bills the org's account by the hour while the pod runs, at the price of the hardware and cloud
          you pick. A stopped pod still costs its volume. Stop or terminate pods you do not use, or add sessions so the
          schedule stops them.
        </p>

        <FormActions error={create.error}>
          <Button variant="primary" disabled={create.isPending || Boolean(problem) || !isConnected}>
            {create.isPending ? 'Creating...' : 'Create pod'}
          </Button>
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        </FormActions>
      </form>
    </Dialog>
  );
}

function useCreatePod(prefix: string, onCreated: () => void) {
  const refresh = useRefreshGodfather(prefix);
  // a pod costs money, so a double click must not make two. the id is made when the form opens, and the api makes
  // one pod per id.
  // Sent with each submit of this form: the API makes one pod for it, however many times it arrives
  const [requestId] = useState(() => crypto.randomUUID());
  return useMutation({
    mutationFn: ({ draft, provider }: { draft: PodDraft; provider: string }) =>
      send(`${godfatherPath(prefix)}/pods`, 'POST', buildPodRequest(draft, provider, requestId)),
    onSuccess: () => {
      refresh();
      onCreated();
    },
  });
}

function NameFields({ prefix, form: { draft, set } }: { prefix: string; form: Form<PodDraft> }) {
  const settings = useGodfatherSettings(prefix);
  const defaultImage = settings.data ? (settings.data.pod_image ?? settings.data.deployment_pod_image) : '';
  return (
    <div className="grid gap-5 sm:grid-cols-2">
      <Field label="Name" hint="Leave empty for a random name">
        <Input value={draft.name} onChange={set('name')} placeholder="workshop" maxLength={100} />
      </Field>
      <Field label="Image" hint="Empty uses the default in Pod settings">
        <Input value={draft.image} onChange={set('image')} placeholder={defaultImage} className="font-mono text-xs" />
      </Field>
    </div>
  );
}

function StorageFields({ form: { draft, set }, hasVolume }: { form: Form<PodDraft>; hasVolume: boolean }) {
  return (
    <div className="grid gap-5 sm:grid-cols-3">
      {hasVolume ? (
        <Field label="Volume (GB)" hint={draft.isCpu ? 'CPU pods have no volume on RunPod.' : 'Kept when the pod stops. 0, or 10 to 2000'}>
          <Input
            type="number"
            min={0}
            max={2000}
            step={1}
            value={draft.isCpu ? '0' : draft.volume}
            onChange={set('volume')}
            disabled={draft.isCpu}
            required
          />
        </Field>
      ) : null}
      <Field label="Container disk (GB)" hint="Lost when the pod stops. 1 to 500">
        <Input type="number" min={1} max={500} step={1} value={draft.disk} onChange={set('disk')} required />
      </Field>
      <Field label="Volume mount path">
        <Input value={draft.mountPath} onChange={set('mountPath')} className="font-mono text-xs" disabled={draft.isCpu} required />
      </Field>
    </div>
  );
}
