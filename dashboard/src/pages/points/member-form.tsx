// Adds a member when member is null, else edits the member's details.
import type { FormEvent } from 'react';
import { Button, Dialog, Field, FormActions, Input } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import type { PointsMember } from '../../lib/types';
import { useSaveMember } from './queries';

export function MemberDialog({
  prefix,
  member,
  open,
  onClose,
}: {
  prefix: string;
  member: PointsMember | null;
  open: boolean;
  onClose: () => void;
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={member ? 'Edit member' : 'Add member'}
      description={member ? (member.email ?? undefined) : 'Add a member to the org by email. A known email adds that person.'}
    >
      <MemberForm prefix={prefix} member={member} onDone={onClose} />
    </Dialog>
  );
}

export type MemberDetails = { name: string; asu_id: string; academic_standing: string; major: string };
type MemberDraft = MemberDetails & { email: string };

function MemberForm({ prefix, member, onDone }: { prefix: string; member: PointsMember | null; onDone: () => void }) {
  const { draft, set } = useDraft<MemberDraft>(() => toDraft(member));
  const save = useSaveMember(prefix, member, onDone);
  const canSave = member !== null || Boolean(draft.email && draft.name);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const { email, ...details } = draft;
    save.mutate(member ? changedDetails(member, details) : { email, ...filledDetails(details) });
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      {member ? null : (
        <Field label="Email">
          <Input type="email" value={draft.email} onChange={set('email')} placeholder="ada@example.edu" required autoFocus />
        </Field>
      )}
      <Field label="Name">
        <Input value={draft.name} onChange={set('name')} required={!member} autoFocus={Boolean(member)} />
      </Field>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Student ID" hint="Optional.">
          <Input value={draft.asu_id} onChange={set('asu_id')} />
        </Field>
        <Field label="Class standing" hint="Optional.">
          <Input value={draft.academic_standing} onChange={set('academic_standing')} placeholder="Junior" />
        </Field>
      </div>
      <Field label="Major" hint="Optional.">
        <Input value={draft.major} onChange={set('major')} />
      </Field>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={save.isPending || !canSave}>
          {member ? 'Save' : 'Add member'}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

const toDraft = (member: PointsMember | null): MemberDraft => ({
  email: member?.email ?? '',
  name: member?.name ?? '',
  asu_id: member?.asu_id ?? '',
  academic_standing: member?.academic_standing ?? '',
  major: member?.major ?? '',
});

const DETAILS = ['name', 'asu_id', 'academic_standing', 'major'] as const;

const filledDetails = (details: MemberDetails) => Object.fromEntries(Object.entries(details).filter(([, value]) => value));

// only send what you changed. if two officers edit the same member, one the major and one the name, both survive.
// The details that differ from the member. An empty field is null, so no member gets an empty student id.
export function changedDetails(member: Partial<Record<keyof MemberDetails, string | null>>, details: MemberDetails) {
  const changes: Partial<Record<keyof MemberDetails, string | null>> = {};
  for (const key of DETAILS) {
    const value = details[key].trim() || null;
    if (value !== (member[key] || null)) changes[key] = value;
  }
  return changes;
}
