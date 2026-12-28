// The ASU sign-in on the ASU submodule card: an officer signs in with NetID, password and Duo. Agents then read Sun
// Devil Central. Only an org that subscribes to ASU sees it; the API refuses the others.
import { useMutation, useQuery } from '@tanstack/react-query';
import { BookOpen, LogIn } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { api, send } from '../lib/api';
import { timeAgo } from '../lib/format';
import { docsPage } from '../lib/links';
import type { AsuState } from '../lib/types';
import { Badge, BusyIcon, Button, cx, Dialog, ErrorNote, Field, FormActions, Input, Spinner } from './ui';

const POLL_MS = 1000;

export function AsuSignIn({ prefix }: { prefix: string }) {
  const [isOpen, setIsOpen] = useState(false);
  const { data: state, error, refetch } = useAsuState(prefix);
  const signOut = useMutation({
    mutationFn: () => send<AsuState>(signInPath(prefix), 'DELETE'),
    onSuccess: () => refetch(),
  });
  if (error) return <ErrorNote error={error} />;
  if (!state) return null;
  return (
    <section aria-label="ASU sign-in" className="mt-3 space-y-2 rounded-md border border-line p-3">
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-xs font-medium">Sun Devil Central</h4>
        <StateBadge state={state} />
        <a
          href={`${docsPage('codebase/integrations')}#sign-in-to-asu`}
          target="_blank"
          rel="noreferrer"
          className="ml-auto flex items-center gap-1 text-xs text-muted transition-colors hover:text-fg"
        >
          <BookOpen className="size-3.5" /> Docs
        </a>
      </div>
      {state.signed_in ? <p className="text-xs text-muted">{signedInLine(state)}</p> : null}
      {!state.signed_in && state.expired_at ? <p className="text-xs text-bad">The sign-in expired {timeAgo(state.expired_at)}.</p> : null}
      {state.attempt && state.attempt.state !== 'done' ? <AttemptNote attempt={state.attempt} /> : null}
      {state.blocked ? <p className="text-xs text-muted">{state.blocked}</p> : null}
      {signOut.error ? <ErrorNote error={signOut.error} /> : null}
      {state.signed_in ? (
        <Button variant="ghost" size="sm" disabled={signOut.isPending || isSigningIn(state)} onClick={() => signOut.mutate()}>
          Sign out
        </Button>
      ) : (
        <Button size="sm" disabled={Boolean(state.blocked) || isSigningIn(state)} onClick={() => setIsOpen(true)}>
          <LogIn className="size-3.5" /> {state.expired_at ? 'Sign in again' : 'Sign in to ASU'}
        </Button>
      )}
      <Dialog open={isOpen} onClose={() => setIsOpen(false)} title="Sign in to ASU" description="Approve the Duo push on your phone.">
        <SignInForm
          prefix={prefix}
          onStarted={() => {
            setIsOpen(false);
            refetch();
          }}
        />
      </Dialog>
    </section>
  );
}

function StateBadge({ state }: { state: AsuState }) {
  if (isSigningIn(state)) return <Badge tone="active">Signing in</Badge>;
  if (state.signed_in) return <Badge tone="ok">Signed in</Badge>;
  if (state.expired_at) return <Badge tone="bad">Sign-in expired</Badge>;
  return <Badge tone="warn">Not signed in</Badge>;
}

type Attempt = NonNullable<AsuState['attempt']>;

// Where the sign-in is now: the Duo code to type, the step that runs, or why it failed.
function AttemptNote({ attempt }: { attempt: Attempt }) {
  const isFailed = attempt.state === 'failed';
  return (
    <div
      role="status"
      className={cx('animate-in rounded-md px-3 py-2.5 text-xs', isFailed ? 'bg-bad/10 text-bad' : 'border border-line text-fg')}
    >
      {attempt.state === 'duo_code' && attempt.code ? (
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-2xl font-semibold tracking-[0.2em] text-fg" aria-label="Duo code">
            {attempt.code}
          </span>
          <span className="text-muted">Enter this code in the Duo app on your phone.</span>
        </div>
      ) : (
        <div className="flex items-center gap-2">
          {isFailed ? null : <Spinner className="size-3.5" />}
          <span>{isFailed ? `Sign-in failed: ${attempt.reason ?? attempt.message}` : attempt.message}</span>
        </div>
      )}
    </div>
  );
}

// The NetID and password go to the API one time. The API does not keep them.
function SignInForm({ prefix, onStarted }: { prefix: string; onStarted: () => void }) {
  const [netid, setNetid] = useState('');
  const [password, setPassword] = useState('');
  const start = useMutation({
    mutationFn: () => send<AsuState>(signInPath(prefix), 'POST', { netid, password }),
    onSuccess: () => {
      setPassword('');
      onStarted();
    },
  });
  const canSubmit = Boolean(netid.trim() && password);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (canSubmit) start.mutate();
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="NetID" hint="Your ASU NetID, such as sparky1.">
        <Input autoComplete="username" value={netid} onChange={(event) => setNetid(event.target.value)} />
      </Field>
      <Field label="Password" hint="Sent to ASU one time. Platform keeps only the browser cookies.">
        <Input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
      </Field>
      <FormActions error={start.error}>
        <Button variant="primary" disabled={!canSubmit || start.isPending}>
          <BusyIcon isBusy={start.isPending} icon={LogIn} className="size-3.5" /> Sign in
        </Button>
      </FormActions>
    </form>
  );
}

const signInPath = (prefix: string) => `/api/dashboard/${prefix}/submodules/asu/signin`;

// Asks every second while a sign-in runs, so the Duo code shows as soon as ASU gives it.
function useAsuState(prefix: string) {
  return useQuery({
    queryKey: ['asu-signin', prefix],
    queryFn: () => api<AsuState>(signInPath(prefix)),
    refetchInterval: (query) => (isSigningIn(query.state.data) ? POLL_MS : false),
  });
}

function isSigningIn(state?: AsuState): boolean {
  return state?.attempt?.state === 'running' || state?.attempt?.state === 'duo_code';
}

function signedInLine(state: AsuState): string {
  const who = state.signed_in_by ? ` by ${state.signed_in_by}` : '';
  const when = state.signed_in_at ? ` ${timeAgo(state.signed_in_at)}` : '';
  return `Signed in${who}${when}. Agents can search Sun Devil Central clubs and club events.`;
}
