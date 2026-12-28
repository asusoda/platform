// Adds the members of the org's Discord server, all or the holders of chosen roles, to the org's members.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Button, cx, Dialog, ErrorNote, FormActions, OkNote, SkeletonRows, TextButton } from '../../components/ui';
import { api, send } from '../../lib/api';
import { refreshPoints } from './queries';

type Role = { id: string; name: string; color: string };
type SyncCounts = { matched: number; new_users: number; joined: number; already: number };

// Discord gives this color to a role that has none.
const NO_COLOR = '#000000';

export function DiscordSyncDialog({ prefix, open, onClose }: { prefix: string; open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title="Add members from Discord" description="Adds new people in your Discord server as members.">
      <DiscordSync prefix={prefix} onDone={onClose} />
    </Dialog>
  );
}

// The dialog builds it again each time it opens, so the roles start unchosen.
function DiscordSync({ prefix, onDone }: { prefix: string; onDone: () => void }) {
  const [chosen, setChosen] = useState<string[]>([]);
  const roles = useRoles(prefix);
  const { preview, sync } = useDiscordSync(prefix, chosen);
  const counts = preview.data;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    sync.mutate();
  };

  if (sync.data) {
    return (
      <div className="space-y-4">
        <OkNote>{addedText(sync.data)}</OkNote>
        <Button onClick={onDone}>Close</Button>
      </div>
    );
  }
  return (
    <form className="space-y-5" onSubmit={submit}>
      <div className="space-y-2">
        <div className="flex items-baseline justify-between">
          <p className="text-sm font-medium">Roles</p>
          {chosen.length ? <TextButton onClick={() => setChosen([])}>Clear ({chosen.length})</TextButton> : null}
        </div>
        <p className="text-xs text-muted">With no role picked, everyone except bots is added.</p>
        {roles.isPending ? <SkeletonRows rows={3} /> : null}
        {roles.isError ? <ErrorNote error={roles.error} /> : null}
        {roles.data ? <RoleChoice roles={roles.data} chosen={chosen} onChange={setChosen} /> : null}
      </div>
      <div className="rounded-lg border border-line bg-panel-2/40 px-3 py-2.5 text-sm" aria-live="polite">
        <PreviewText counts={counts} error={preview.error} />
      </div>
      <FormActions error={sync.error}>
        <Button variant="primary" disabled={!counts || counts.joined === 0 || sync.isPending}>
          <RefreshCw className={cx('size-4', sync.isPending && 'animate-spin')} />
          {submitLabel(sync.isPending, counts)}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

function RoleChoice({ roles, chosen, onChange }: { roles: Role[]; chosen: string[]; onChange: (chosen: string[]) => void }) {
  return (
    <div className="flex max-h-48 flex-wrap gap-1.5 overflow-y-auto">
      {roles.map((role) => {
        const isChosen = chosen.includes(role.id);
        return (
          <button
            key={role.id}
            type="button"
            aria-pressed={isChosen}
            onClick={() => onChange(isChosen ? chosen.filter((id) => id !== role.id) : [...chosen, role.id])}
            className={cx(
              'inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md border px-2 text-xs transition-colors',
              isChosen ? 'border-accent bg-accent/10 text-fg' : 'border-line text-muted hover:bg-panel-2 hover:text-fg',
            )}
          >
            <span className="size-2 rounded-full" style={{ backgroundColor: role.color === NO_COLOR ? 'var(--color-muted)' : role.color }} />
            {role.name}
          </button>
        );
      })}
    </div>
  );
}

// How many people the sync would add. counts is undefined while the API counts them.
function PreviewText({ counts, error }: { counts?: SyncCounts; error: Error | null }) {
  if (error) return <span className="text-bad">{error.message}</span>;
  if (!counts) return <span className="text-muted">Counting server members...</span>;
  return (
    <>
      <span className="font-medium">{plural(counts.joined, 'member')} to add</span>
      <span className="text-muted">
        {' '}
        of {counts.matched} {counts.matched === 1 ? 'person' : 'people'} who match. {counts.already} already members
        {counts.new_users ? `, ${counts.new_users} new to Platform` : ''}.
      </span>
    </>
  );
}

function submitLabel(isPending: boolean, counts?: SyncCounts): string {
  if (isPending) return 'Adding...';
  return counts ? `Add ${plural(counts.joined, 'member')}` : 'Add members';
}

function addedText({ joined, new_users, already }: SyncCounts): string {
  const isNew = new_users ? `, ${new_users} of them new to Platform` : '';
  return `Added ${plural(joined, 'member')}${isNew}. ${already} were members already.`;
}

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`;

function useRoles(prefix: string) {
  return useQuery({
    queryKey: ['users', prefix, 'discord-roles'],
    queryFn: () => api<{ roles: Role[] }>(`/api/users/${prefix}/discord/roles`).then((body) => body.roles),
    staleTime: 300_000,
    retry: false,
  });
}

// preview counts with dry_run, again after each change of the roles. sync adds the people.
function useDiscordSync(prefix: string, roles: string[]) {
  const client = useQueryClient();
  const run = (dryRun: boolean) => send<SyncCounts>(`/api/users/${prefix}/discord/sync`, 'POST', { roles, dry_run: dryRun });
  const preview = useQuery({
    queryKey: ['users', prefix, 'discord-sync-preview', roles.join(',')],
    queryFn: () => run(true),
    staleTime: 30_000,
    retry: false,
  });
  const sync = useMutation({
    mutationFn: () => run(false),
    onSuccess: () => {
      refreshPoints(client, prefix);
      client.invalidateQueries({ queryKey: ['users', prefix, 'discord-sync-preview'] });
    },
  });
  return { preview, sync };
}
