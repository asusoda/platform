// Invites people of the org to a shared app, and shows what happened to each email.
import { UserPlus } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Badge, BusyIcon, Button, Field, FormActions, Textarea } from '../../components/ui';
import type { SharedApp } from '../../lib/types';
import { useInviteToApp } from './use-shared';

export function InviteForm({ prefix, app, onDone }: { prefix: string; app: SharedApp; onDone: () => void }) {
  const [text, setText] = useState('');
  const invite = useInviteToApp(prefix, app);
  const emails = parseEmails(text);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    invite.mutate(emails);
  };
  if (invite.data) return <InviteResults app={app} results={invite.data.results} onDone={onDone} />;
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="Emails" hint="One per line. Platform never sees their master passwords.">
        <Textarea rows={4} value={text} onChange={(event) => setText(event.target.value)} placeholder={'ada@example.org\ngrace@example.org'} />
      </Field>
      <FormActions error={invite.error}>
        <Button variant="primary" disabled={!emails.length || invite.isPending}>
          <BusyIcon isBusy={invite.isPending} icon={UserPlus} /> Invite
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

// results has one line for each email. The API starts a refusal with "not ", such as "not invited".
function InviteResults({ app, results, onDone }: { app: SharedApp; results: Record<string, string>; onDone: () => void }) {
  return (
    <div className="space-y-4">
      <ul className="space-y-1 text-sm">
        {Object.entries(results).map(([email, result]) => (
          <li key={email} className="flex items-center justify-between gap-3">
            <span className="truncate">{email}</span>
            <Badge tone={result.startsWith('not ') ? 'bad' : 'ok'}>{result}</Badge>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted">
        Each person opens {app.url ?? 'the vault'}, creates an account with that email and sets their own master password. The first one creates
        the org's organization in the vault and adds the others.
      </p>
      <FormActions>
        <Button variant="primary" onClick={onDone}>
          Done
        </Button>
      </FormActions>
    </div>
  );
}

// The emails in free text: one per line, or split by commas or spaces. Each email counts once.
function parseEmails(text: string): string[] {
  return [...new Set(text.split(/[\s,;]+/).filter(Boolean))];
}
