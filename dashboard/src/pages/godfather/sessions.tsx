// The sessions of a pod: times when it starts and stops by itself, such as for a workshop.
import { useMutation, useQuery } from '@tanstack/react-query';
import { CalendarClock } from 'lucide-react';
import type { FormEvent } from 'react';
import { Badge, Button, DeleteButton, Dialog, EmptyState, ErrorNote, Field, FormActions, Input, SkeletonRows } from '../../components/ui';
import { api, send } from '../../lib/api';
import { useDraft } from '../../lib/draft';
import { duration, localToIso, toLocalInput, when } from '../../lib/format';
import type { Pod, PodSession } from '../../lib/types';
import { podPath, useRefreshGodfather } from './shared';

const HOUR_MS = 3_600_000;
const MAX_HOURS = 24;

export function SessionsDialog({ prefix, pod, onClose }: { prefix: string; pod: Pod; onClose: () => void }) {
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Sessions on ${pod.name}`}
      description="The pod starts 10 minutes before a session and stops after it."
    >
      <div className="space-y-6">
        <AddSessionForm prefix={prefix} pod={pod} />
        <Sessions prefix={prefix} pod={pod} />
      </div>
    </Dialog>
  );
}

function AddSessionForm({ prefix, pod }: { prefix: string; pod: Pod }) {
  const { draft, setDraft, set } = useDraft(emptySession);
  const refresh = useRefreshGodfather(prefix);
  const problem = windowProblem(draft.start, draft.stop);
  const startAt = localToIso(draft.start);
  const stopAt = localToIso(draft.stop);
  const add = useMutation({
    mutationFn: () =>
      send(`${podPath(prefix, pod.id)}/sessions`, 'POST', { title: draft.title.trim() || undefined, start_at: startAt, stop_at: stopAt }),
    onSuccess: () => {
      refresh();
      setDraft((current) => ({ ...current, title: '' }));
    },
  });
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!problem) add.mutate();
  };
  return (
    <form className="space-y-4" onSubmit={submit}>
      <Field label="Title" hint="Optional, such as the workshop name">
        <Input value={draft.title} onChange={set('title')} placeholder="Intro to PyTorch" maxLength={200} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Starts">
          <Input type="datetime-local" value={draft.start} onChange={set('start')} required />
        </Field>
        <Field label="Stops">
          <Input type="datetime-local" value={draft.stop} onChange={set('stop')} required />
        </Field>
      </div>
      <p className={problem ? 'text-xs text-bad' : 'text-xs text-muted'}>
        {problem ?? `Times are in ${timeZone}. ${duration(startAt, stopAt)} long, at most ${MAX_HOURS} hours.`}
      </p>
      <FormActions error={add.error}>
        <Button variant="primary" disabled={add.isPending || Boolean(problem)}>
          Add session
        </Button>
      </FormActions>
    </form>
  );
}

function Sessions({ prefix, pod }: { prefix: string; pod: Pod }) {
  const list = useQuery({
    queryKey: ['godfather', prefix, 'sessions', pod.id],
    queryFn: () => api<{ sessions: PodSession[] }>(`${podPath(prefix, pod.id)}/sessions`).then((body) => body.sessions),
  });
  const sessions = list.data ?? [];
  if (list.isLoading) {
    return (
      <div className="rounded-lg border border-line">
        <SkeletonRows rows={2} />
      </div>
    );
  }
  if (list.error) return <ErrorNote error={list.error} />;
  if (!sessions.length) {
    return (
      <div className="rounded-lg border border-dashed border-line">
        <EmptyState icon={CalendarClock}>No sessions yet.</EmptyState>
      </div>
    );
  }
  return (
    <div className="space-y-5">
      <SessionList title="Upcoming" prefix={prefix} pod={pod} sessions={sessions.filter((session) => !session.finished)} />
      <SessionList title="Past" prefix={prefix} pod={pod} sessions={sessions.filter((session) => session.finished).reverse()} />
    </div>
  );
}

function SessionList({ title, prefix, pod, sessions }: { title: string; prefix: string; pod: Pod; sessions: PodSession[] }) {
  if (!sessions.length) return null;
  return (
    <section>
      <h3 className="mb-2 text-xs font-medium text-muted">{title}</h3>
      <ul className="rounded-lg border border-line">
        {sessions.map((session) => (
          <SessionRow key={session.id} prefix={prefix} pod={pod} session={session} />
        ))}
      </ul>
    </section>
  );
}

function SessionRow({ prefix, pod, session }: { prefix: string; pod: Pod; session: PodSession }) {
  const refresh = useRefreshGodfather(prefix);
  const remove = useMutation({
    mutationFn: () => send(`${podPath(prefix, pod.id)}/sessions/${session.id}`, 'DELETE'),
    onSuccess: refresh,
  });
  return (
    <li className="flex items-center gap-3 border-b border-line px-4 py-2.5 last:border-0">
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate text-sm font-medium">{session.title || 'Session'}</span>
          <SessionState session={session} />
        </div>
        <div className="mt-0.5 truncate text-xs text-muted tabular-nums">
          {when(session.start_at)} · {duration(session.start_at, session.stop_at)}
        </div>
        {remove.error ? <div className="mt-1 text-xs text-bad">{remove.error.message}</div> : null}
      </div>
      {session.finished ? null : (
        <DeleteButton
          label={`Delete ${session.title || 'session'}`}
          question={`Delete ${session.title || 'this session'}?${session.started ? ' The pod stops at the next schedule run.' : ''}`}
          disabled={remove.isPending}
          onDelete={() => remove.mutate()}
        />
      )}
    </li>
  );
}

function SessionState({ session }: { session: PodSession }) {
  if (session.finished) return <Badge>Done</Badge>;
  if (session.started) return <Badge tone="active">Running</Badge>;
  return <Badge tone="ok">Scheduled</Badge>;
}

// A new session starts at the next full hour and takes two hours. The times are datetime-local values.
function emptySession() {
  const start = new Date();
  start.setHours(start.getHours() + 1, 0, 0, 0);
  const stop = new Date(start.getTime() + 2 * HOUR_MS);
  return { title: '', start: toLocalInput(start), stop: toLocalInput(stop) };
}

// returns the problem as a sentence, or null when its fine. so one function decides if the button works and what
// the text under it says.
function windowProblem(start: string, stop: string): string | null {
  if (!start || !stop) return 'Pick a start and a stop time.';
  const startMs = new Date(start).getTime();
  const stopMs = new Date(stop).getTime();
  if (stopMs <= startMs) return 'The stop time must be after the start time.';
  if (stopMs - startMs > MAX_HOURS * HOUR_MS) return `A session can be at most ${MAX_HOURS} hours long.`;
  if (stopMs <= Date.now()) return 'The stop time is in the past.';
  return null;
}
