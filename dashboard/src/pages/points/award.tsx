// Gives points to one member, or takes them away with a negative number.
import type { FormEvent } from 'react';
import { Button, Dialog, Field, FormActions, Input } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import type { PointsMember } from '../../lib/types';
import { useAwardPoints } from './queries';

export function AwardDialog({
  prefix,
  members,
  open,
  onClose,
  member = '',
}: {
  prefix: string;
  members: PointsMember[];
  open: boolean;
  onClose: () => void;
  // The member the form starts with, such as the one open in the member drawer.
  member?: string;
}) {
  return (
    <Dialog open={open} onClose={onClose} title="Award points" description="A negative number takes points away.">
      <AwardForm prefix={prefix} members={members} member={member} onDone={onClose} />
    </Dialog>
  );
}

// The dialog builds it again each time it opens, so it always starts empty.
function AwardForm({ prefix, members, member, onDone }: { prefix: string; members: PointsMember[]; member: string; onDone: () => void }) {
  const { draft, set } = useDraft({ member, points: '', event: '', awardedBy: '' });
  const award = useAwardPoints(prefix, onDone);
  const points = Number(draft.points);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    award.mutate({ member: draft.member, points, event: draft.event || null, awardedBy: draft.awardedBy || null });
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="Member" hint="Email, username or Discord user ID.">
        <Input value={draft.member} onChange={set('member')} list="points-members" placeholder="ada@example.edu" required autoFocus />
      </Field>
      <datalist id="points-members">
        {members.map((candidate) =>
          candidate.email ? (
            <option key={candidate.id} value={candidate.email}>
              {candidate.name}
            </option>
          ) : null,
        )}
      </datalist>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Points">
          <Input type="number" step="any" value={draft.points} onChange={set('points')} placeholder="10" required />
        </Field>
        <Field label="Event" hint="Optional. Groups the entry on the Events tab.">
          <Input value={draft.event} onChange={set('event')} placeholder="Build night" />
        </Field>
      </div>
      <Field label="Awarded by" hint="Optional. Empty records your name.">
        <Input value={draft.awardedBy} onChange={set('awardedBy')} />
      </Field>
      <FormActions error={award.error}>
        <Button variant="primary" disabled={!draft.member || !points || award.isPending}>
          Award points
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}
