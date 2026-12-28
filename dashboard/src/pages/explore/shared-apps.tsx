// The shared apps an org can use: the deployment runs one copy, and each org gets its own space in it.
import { ArrowUpRight, Plus, UserPlus } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, Dialog, ErrorNote } from '../../components/ui';
import { matchesSearch } from '../../lib/search';
import type { SharedApp } from '../../lib/types';
import { InviteForm } from './invite-form';
import { useLeaveApp, useSharedApps } from './use-shared';

export function SharedApps({ prefix, search }: { prefix: string; search: string }) {
  const [inviting, setInviting] = useState<SharedApp | null>(null);
  const list = useSharedApps(prefix);
  const leave = useLeaveApp(prefix);
  const apps = (list.data?.apps ?? []).filter((app) => matchesSearch(search, [app.name, app.description]));
  const close = () => setInviting(null);
  if (list.error) return <ErrorNote error={list.error} />;
  if (!apps.length) return null;
  return (
    <section aria-label="Shared apps" className="space-y-3">
      <h2 className="text-xs font-medium tracking-wide text-muted uppercase">Apps</h2>
      {leave.error ? <ErrorNote error={leave.error} /> : null}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {apps.map((app) => (
          <SharedAppCard key={app.name} app={app} isBusy={leave.isPending} onInvite={() => setInviting(app)} onLeave={() => leave.mutate(app)} />
        ))}
      </div>
      <Dialog
        open={inviting !== null}
        onClose={close}
        title={inviting ? `${appTitle(inviting)}: invite people` : ''}
        description="Each person gets an account in the shared app. Your org's items stay in your org's space."
      >
        {inviting ? <InviteForm prefix={prefix} app={inviting} onDone={close} /> : null}
      </Dialog>
    </section>
  );
}

type SharedAppCardProps = { app: SharedApp; isBusy: boolean; onInvite: () => void; onLeave: () => void };

function SharedAppCard({ app, isBusy, onInvite, onLeave }: SharedAppCardProps) {
  const InviteIcon = app.subscribed ? UserPlus : Plus;
  return (
    <Card className="flex flex-col p-4" data-shared-app={app.name}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold">
            {appTitle(app)}
            {app.url ? (
              <a href={app.url} target="_blank" rel="noreferrer" aria-label={`Open ${app.name}`} className="text-muted hover:text-fg">
                <ArrowUpRight className="size-4" />
              </a>
            ) : null}
          </h3>
          <p className="mt-1 line-clamp-2 text-sm text-pretty text-muted">{app.description}</p>
        </div>
        {app.subscribed ? <Badge tone="ok">Subscribed</Badge> : null}
      </div>
      {app.subscribed && app.invited.length ? (
        <p className="mt-3 truncate text-xs text-muted" title={app.invited.join(', ')}>
          Invited: {app.invited.join(', ')}
        </p>
      ) : null}
      <div className="mt-auto flex items-center justify-between gap-3 pt-4">
        <span className="text-xs text-muted tabular-nums">
          {app.subscribers} {app.subscribers === 1 ? 'org' : 'orgs'}
        </span>
        <div className="flex gap-1">
          {app.subscribed ? (
            <Button variant="ghost" size="sm" disabled={isBusy} onClick={onLeave}>
              Unsubscribe
            </Button>
          ) : null}
          <Button size="sm" onClick={onInvite}>
            <InviteIcon className="size-3.5" /> {app.subscribed ? 'Invite' : 'Subscribe'}
          </Button>
        </div>
      </div>
    </Card>
  );
}

const appTitle = (app: SharedApp) => app.name.charAt(0).toUpperCase() + app.name.slice(1);
