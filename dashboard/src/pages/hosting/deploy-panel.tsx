// The deploy form: choose a tag, look at what the provider gets, then deploy.
import { Rocket } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { BusyIcon, Button, cx, Field, FormActions, Input } from '../../components/ui';
import type { App } from '../../lib/types';
import { providerTitle, useProviders } from './providers';
import { DEFAULT_MANIFEST_PATH, ProviderRequest, TAG_PATTERN } from './shared';
import { type DeployRequest, useDeploy } from './use-apps';

export function DeployPanel({
  prefix,
  app,
  initialTag = '',
  onDone,
}: {
  prefix: string;
  app: App;
  initialTag?: string;
  onDone: () => void;
}) {
  const host = providerTitle(useProviders(prefix).data, app.provider);
  const [tag, setTag] = useState(initialTag);
  const [ref, setRef] = useState('');
  const { preview, deploy } = useDeploy(prefix, app.name, onDone);
  const isTagValid = TAG_PATTERN.test(tag);

  // you preview tag A, then type tag B and press deploy. now you deploy something you never saw. so every edit
  // throws the preview away and you have to look again.
  const edit = (setValue: (value: string) => void) => (event: { target: { value: string } }) => {
    setValue(event.target.value.trim());
    preview.reset();
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!isTagValid) return;
    // Only an app with a repository reads its manifest at a git ref
    const request: DeployRequest = app.repo && ref ? { tag, ref } : { tag };
    if (preview.isSuccess) deploy.mutate(request);
    else preview.mutate(request);
  };

  return (
    <form className="space-y-4 rounded-lg border border-line p-4" onSubmit={submit}>
      <div className={cx('grid gap-4', app.repo && 'sm:grid-cols-2')}>
        <TagField tag={tag} isValid={!tag || isTagValid} onChange={edit(setTag)} />
        {app.repo ? (
          <Field label="Git ref (optional)" hint={`The commit or branch to read ${app.manifest_path ?? DEFAULT_MANIFEST_PATH} at. Empty reads the default branch.`}>
            <Input value={ref} onChange={edit(setRef)} placeholder="main or a commit SHA" className="font-mono" />
          </Field>
        ) : null}
      </div>
      {preview.data ? (
        <ProviderRequest host={host} request={preview.data.request}>
          <p className="mt-2 text-xs text-muted">
            {preview.data.request.method === 'POST'
              ? `Creates the pod. It starts billing on the org's ${host} account.`
              : 'Changes the image of the pod, which restarts it. The container disk is erased; volumes stay.'}
          </p>
        </ProviderRequest>
      ) : null}
      <FormActions error={preview.error ?? deploy.error}>
        {preview.isSuccess ? (
          <Button variant="primary" disabled={deploy.isPending}>
            <BusyIcon isBusy={deploy.isPending} icon={Rocket} />
            Deploy {tag}
          </Button>
        ) : (
          <Button variant="primary" disabled={!isTagValid || preview.isPending}>
            <BusyIcon isBusy={preview.isPending} />
            Preview
          </Button>
        )}
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

function TagField({ tag, isValid, onChange }: { tag: string; isValid: boolean; onChange: (event: { target: { value: string } }) => void }) {
  return (
    <Field label="Image tag" hint={isValid ? 'A tag such as v1.2.0, or a sha256 digest.' : 'Not a valid tag or sha256 digest.'}>
      <Input value={tag} onChange={onChange} placeholder="v1.2.0" className="font-mono" aria-invalid={!isValid} required autoFocus />
    </Field>
  );
}
