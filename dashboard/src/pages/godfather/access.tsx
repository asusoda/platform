// Who may connect to a pod: every member, or the listed ones.
import { useMutation } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { Button, Dialog, FormActions, Switch } from '../../components/ui';
import { send } from '../../lib/api';
import type { Pod } from '../../lib/types';
import { podPath, useRefreshGodfather } from './shared';
import { UsersEditor } from './users-editor';

export function AccessDialog({ prefix, pod, onClose }: { prefix: string; pod: Pod; onClose: () => void }) {
  const [isPublic, setIsPublic] = useState(pod.is_public);
  const [users, setUsers] = useState(pod.allowed_users);
  const refresh = useRefreshGodfather(prefix);
  const save = useMutation({
    mutationFn: () => send(podPath(prefix, pod.id), 'PUT', { is_public: isPublic, allowed_users: users }),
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
    <Dialog open onClose={onClose} title={`Access to ${pod.name}`} description="Officers can always connect.">
      <form className="space-y-5" onSubmit={submit}>
        <PublicSwitch checked={isPublic} onChange={setIsPublic} />
        <UsersEditor prefix={prefix} users={users} onChange={setUsers} />
        <FormActions error={save.error}>
          <Button variant="primary" disabled={save.isPending}>
            Save access
          </Button>
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        </FormActions>
      </form>
    </Dialog>
  );
}

export function PublicSwitch({ checked, onChange }: { checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-lg border border-line p-3">
      <div>
        <div className="text-sm font-medium">Open to all members</div>
        <div className="mt-0.5 text-xs text-muted">Every member of the Discord server can connect while it runs.</div>
      </div>
      <Switch checked={checked} onChange={onChange} label="Open to all members" />
    </div>
  );
}
