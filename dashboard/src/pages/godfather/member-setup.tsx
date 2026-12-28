// The member setup of a pod: a repo cloned and a script run in each member's folder on their next connection.
// Off when both are empty. Pods need godfather-base 2.4.0 or later.
import { useMutation } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { Button, Dialog, Field, FormActions, Input, Textarea } from '../../components/ui';
import { send } from '../../lib/api';
import type { MemberSetup, Pod } from '../../lib/types';
import { podPath, useRefreshGodfather } from './shared';

export const NO_SETUP: MemberSetup = { repo: '', script: '' };

// The request value: null turns member setup off.
export function buildMemberSetup(setup: MemberSetup): MemberSetup | null {
  return setup.repo.trim() || setup.script.trim() ? { repo: setup.repo.trim(), script: setup.script } : null;
}

export function MemberSetupFields({ value, onChange }: { value: MemberSetup; onChange: (setup: MemberSetup) => void }) {
  return (
    <div className="grid gap-4">
      <Field label="Repo to clone" hint="A public https git URL. Cloned into each member's folder.">
        <Input
          value={value.repo}
          onChange={(event) => onChange({ ...value, repo: event.target.value })}
          placeholder="https://github.com/org/workshop.git"
          maxLength={300}
          className="font-mono text-xs"
        />
      </Field>
      <Field label="Setup script" hint="Runs with bash as the member, in their folder, after the clone.">
        <Textarea
          value={value.script}
          onChange={(event) => onChange({ ...value, script: event.target.value })}
          placeholder="pip install --user -r workshop/requirements.txt"
          maxLength={20000}
          spellCheck={false}
          className="font-mono text-xs"
        />
      </Field>
    </div>
  );
}

export function MemberSetupDialog({ prefix, pod, onClose }: { prefix: string; pod: Pod; onClose: () => void }) {
  const [setup, setSetup] = useState<MemberSetup>(pod.member_setup ?? NO_SETUP);
  const refresh = useRefreshGodfather(prefix);
  const save = useMutation({
    mutationFn: () => send(podPath(prefix, pod.id), 'PUT', { member_setup: buildMemberSetup(setup) }),
    onSuccess: () => {
      refresh();
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <Dialog
      open
      onClose={onClose}
      wide
      title={`Member setup for ${pod.name}`}
      description="Runs once for each member on their next connection."
    >
      <form className="space-y-5" onSubmit={submit}>
        <MemberSetupFields value={setup} onChange={setSetup} />
        <FormActions error={save.error}>
          <Button variant="primary" disabled={save.isPending}>
            Save setup
          </Button>
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        </FormActions>
      </form>
    </Dialog>
  );
}
