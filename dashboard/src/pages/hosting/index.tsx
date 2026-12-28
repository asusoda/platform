// The Hosting page: the apps that the org deploys to its hosting providers.
import { Boxes, LayoutTemplate, Plus } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Navigate, useSearchParams } from 'react-router';
import { IntegrationHint } from '../../components/integration-hint';
import { Button, Card, CardHeader, Dialog, EmptyState, ErrorAbove, Mono, Notice, PageHeader, SkeletonRows } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import type { App, AppKind } from '../../lib/types';
import { AppPanel } from './detail';
import { DEFAULT_PROVIDER, providerTitle, useProviders } from './providers';
import { RegisterApp } from './register';
import { AppTable } from './table';
import { TemplatePicker } from './templates';
import { useApps } from './use-apps';

// Apps are grouped by what they are for; the host is a detail of each app.
const KINDS: { kind: AppKind; title: string }[] = [
  { kind: 'bot', title: 'Bots' },
  { kind: 'agent', title: 'Agents' },
  { kind: 'site', title: 'Sites' },
  { kind: 'service', title: 'Services' },
];

export function HostingPage() {
  const [params] = useSearchParams();
  // Member pods moved to the Godfather page.
  return params.get('tab') === 'pods' ? <Navigate to="../godfather" replace /> : <Apps />;
}

// The dialog that is open. deployTag is the tag for the deploy form of an app just made from a template.
type OpenDialog = { kind: 'register' } | { kind: 'templates' } | { kind: 'app'; name: string; deployTag: string | null };

function Apps() {
  const { prefix } = useCurrentOrg();
  const [dialog, setDialog] = useState<OpenDialog | null>(null);
  const [notice, setNotice] = useState<ReactNode>(null);
  const list = useApps(prefix);
  const apps = list.data?.apps ?? [];
  const providers = useProviders(prefix).data;
  const openApp = (name: string, deployTag: string | null = null) => setDialog({ kind: 'app', name, deployTag });
  const close = () => setDialog(null);

  const actions = (
    <div className="flex gap-2">
      <Button onClick={() => setDialog({ kind: 'templates' })} aria-label="Templates">
        <LayoutTemplate className="size-4" /> <span className="hidden sm:inline">Templates</span>
      </Button>
      <Button variant="primary" onClick={() => setDialog({ kind: 'register' })} aria-label="Register app" disabled={!list.data}>
        <Plus className="size-4" /> <span className="hidden sm:inline">Register app</span>
      </Button>
    </div>
  );
  return (
    <>
      <PageHeader action={actions} />
      {providers?.some((provider) => provider.configured) ? null : (
        <IntegrationHint keys={providers?.map((provider) => provider.integration) ?? [DEFAULT_PROVIDER]} />
      )}
      {notice ? <Notice onDismiss={() => setNotice(null)}>{notice}</Notice> : null}
      <ErrorAbove error={list.error} />
      {list.isLoading ? (
        <Card>
          <SkeletonRows />
        </Card>
      ) : (
        <AppGroups
          apps={apps}
          empty={
            <EmptyState icon={Boxes} title="No apps" action={actions}>
              Start from a template, or register a manifest.
            </EmptyState>
          }
          renderTable={(group) => <AppTable apps={group} providers={providers} onOpen={openApp} />}
        />
      )}

      <Dialog open={dialog?.kind === 'register'} onClose={close} title="Register app" wide>
        <RegisterApp prefix={prefix} existing={apps.map((app) => app.name)} onRegistered={openApp} onCancel={close} />
      </Dialog>
      <Dialog open={dialog?.kind === 'templates'} onClose={close} title="Templates" wide>
        {dialog?.kind === 'templates' ? <TemplatePicker prefix={prefix} onCreated={(name, tag) => openApp(name, tag ?? '')} /> : null}
      </Dialog>
      <AppDialog
        prefix={prefix}
        open={dialog?.kind === 'app' ? dialog : null}
        apps={apps}
        onClose={close}
        onDeleted={(app, podId) => {
          close();
          setNotice(<DeletedNote name={app.name} podId={podId} host={providerTitle(providers, app.provider)} />);
        }}
      />
    </>
  );
}

function AppGroups({ apps, empty, renderTable }: { apps: App[]; empty: ReactNode; renderTable: (group: App[]) => ReactNode }) {
  if (!apps.length) return <Card>{empty}</Card>;
  return (
    <div className="grid gap-6">
      {KINDS.map(({ kind, title }) => {
        const group = apps.filter((app) => app.kind === kind);
        if (!group.length) return null;
        return (
          <Card key={kind}>
            <CardHeader title={title} hint={`${group.length} ${group.length === 1 ? 'app' : 'apps'}`} />
            {renderTable(group)}
          </Card>
        );
      })}
    </div>
  );
}

function AppDialog({
  prefix,
  open,
  apps,
  onClose,
  onDeleted,
}: {
  prefix: string;
  open: { name: string; deployTag: string | null } | null;
  apps: App[];
  onClose: () => void;
  onDeleted: (app: App, podId: string | null) => void;
}) {
  const app = apps.find((candidate) => candidate.name === open?.name);
  return (
    <Dialog open={open !== null} onClose={onClose} title={open?.name ?? ''} description={app ? sourceText(app) : undefined} wide>
      {open ? <AppPanel key={open.name} prefix={prefix} name={open.name} deployTag={open.deployTag} onDeleted={onDeleted} /> : null}
    </Dialog>
  );
}

const sourceText = (app: App) => (app.repo ? `From ${app.repo}` : 'Inline manifest');

// podId is set when the provider keeps the pod, so the officer must stop it there.
function DeletedNote({ name, podId, host }: { name: string; podId: string | null; host: string }) {
  if (!podId) return <>Deleted {name}.</>;
  return (
    <>
      Deleted {name}. The pod <Mono className="text-fg">{podId}</Mono> still runs and bills; terminate it on {host}.
    </>
  );
}
