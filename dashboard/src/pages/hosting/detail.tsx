// One app: its facts, the buttons that act on it, its pod, its deployments and its manifest.
import { GitBranch, History, Rocket, ScrollText, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { LogsView } from '../../components/logs';
import { Badge, Button, ErrorNote, Mono, SkeletonRows } from '../../components/ui';
import { deployTone, timeAgo } from '../../lib/format';
import type { App } from '../../lib/types';
import { RunControls } from './controls';
import { DeletePanel } from './delete-panel';
import { DeployPanel } from './deploy-panel';
import { Deployments } from './deployments';
import { ManifestSection } from './manifest';
import { PodStatus } from './pod-status';
import { RollbackPanel } from './rollback-panel';
import { Fact, Label } from './shared';
import { appPath, useApp } from './use-apps';

// The form or the log that is open under the buttons.
type Panel = 'deploy' | 'rollback' | 'logs' | 'delete';

// deployTag, when set, opens the deploy form with that tag.
export function AppPanel({
  prefix,
  name,
  deployTag = null,
  onDeleted,
}: {
  prefix: string;
  name: string;
  deployTag?: string | null;
  onDeleted: (app: App, podId: string | null) => void;
}) {
  const [panel, setPanel] = useState<Panel | null>(deployTag === null ? null : 'deploy');
  const { data: app, error, isLoading } = useApp(prefix, name);
  if (isLoading) return <SkeletonRows rows={5} />;
  if (error || !app) return <ErrorNote error={error ?? 'No data'} />;
  const close = () => setPanel(null);
  return (
    <div className="space-y-6">
      <AppFacts app={app} />
      <AppButtons prefix={prefix} app={app} panel={panel} setPanel={setPanel} />
      {panel === 'deploy' ? <DeployPanel prefix={prefix} app={app} initialTag={deployTag ?? ''} onDone={close} /> : null}
      {panel === 'rollback' ? <RollbackPanel prefix={prefix} app={app} onDone={close} /> : null}
      {panel === 'delete' ? (
        <DeletePanel prefix={prefix} app={app} onCancel={close} onDeleted={(podId) => onDeleted(app, podId)} />
      ) : null}
      {panel === 'logs' ? <LogsView url={`${appPath(prefix, app.name)}/logs`} /> : null}

      <section>
        <Label>{app.provider === 'server' ? 'Container' : 'Pod'}</Label>
        <PodStatus prefix={prefix} app={app} />
      </section>
      <section>
        <Label>Deployments</Label>
        <Deployments app={app} />
      </section>
      <ManifestSection key={app.updated_at} prefix={prefix} app={app} />
    </div>
  );
}

function AppFacts({ app }: { app: App }) {
  const latest = app.latest_deployment;
  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
      <Fact label="Status">
        <Badge tone={deployTone(latest?.status ?? null)}>{latest?.status ?? 'not deployed'}</Badge>
      </Fact>
      <Fact label="Current tag">
        <Mono className="text-fg">{app.current_tag ?? '-'}</Mono>
      </Fact>
      <Fact label="Last deploy">
        <span className="text-muted tabular-nums">{timeAgo(latest?.started_at)}</span>
      </Fact>
      <Fact label="Source">
        {app.repo ? (
          <span className="inline-flex max-w-full items-center gap-1.5">
            <GitBranch className="size-3.5 shrink-0 text-muted" />
            <span className="truncate">{app.repo}</span>
          </span>
        ) : (
          <span className="text-muted">inline manifest</span>
        )}
      </Fact>
    </div>
  );
}

function AppButtons({
  prefix,
  app,
  panel,
  setPanel,
}: {
  prefix: string;
  app: App;
  panel: Panel | null;
  setPanel: (panel: Panel | null) => void;
}) {
  const toggle = (target: Panel) => () => setPanel(panel === target ? null : target);
  // Deploy and Logs stay dark while their panel is open.
  const openVariant = (target: Panel) => (panel === target ? 'primary' : 'secondary');
  return (
    <div className="flex flex-wrap gap-2">
      <Button variant={openVariant('deploy')} onClick={toggle('deploy')}>
        <Rocket className="size-4" /> Deploy
      </Button>
      <Button onClick={toggle('rollback')} title="Deploy the last healthy tag again">
        <History className="size-4" /> Roll back
      </Button>
      <RunControls prefix={prefix} app={app} />
      {app.provider === 'server' && app.pod_id ? (
        <Button variant={openVariant('logs')} onClick={toggle('logs')}>
          <ScrollText className="size-4" /> Logs
        </Button>
      ) : null}
      <Button variant="danger" className="sm:ml-auto" onClick={toggle('delete')}>
        <Trash2 className="size-4" /> Delete
      </Button>
    </div>
  );
}
