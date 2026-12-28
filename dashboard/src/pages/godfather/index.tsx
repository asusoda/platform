// Pods that members connect to with the Godfather CLI.
import { Cpu, ExternalLink, KeyRound, Plus, Settings2 } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, CardHeader, EmptyState, LinkButton, ListBody, PageHeader, Stat, StatGrid } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { useOverview } from '../../lib/queries';
import type { Pod } from '../../lib/types';
import { AccessDialog } from './access';
import { FilesDialog } from './files';
import { MemberSetupDialog } from './member-setup';
import { NewPodDialog } from './new-pod';
import { PodMembersDialog } from './people';
import { type PodDialog, PodsTable } from './pods';
import { SessionsDialog } from './sessions';
import { GodfatherSettingsDialog } from './settings';
import { costLabel, isMissingKey, usePods } from './shared';
import { TerminateDialog } from './terminate';
import { UpcomingSessions } from './upcoming';

export function GodfatherPage() {
  const { prefix } = useCurrentOrg();
  const pods = usePods(prefix);
  const [isCreating, setIsCreating] = useState(false);
  const [isEditingSettings, setIsEditingSettings] = useState(false);
  const [dialog, setDialog] = useState<PodDialog | null>(null);
  const missingKey = isMissingKey(pods.error);
  const list = pods.data ?? [];

  return (
    <>
      <PageHeader
        action={
          <div className="flex gap-2">
            <LinkButton to={`/godfather/${encodeURIComponent(prefix)}`} target="_blank" aria-label="Member page">
              <ExternalLink className="size-4" /> <span className="hidden sm:inline">Member page</span>
            </LinkButton>
            <Button onClick={() => setIsEditingSettings(true)} aria-label="Pod settings">
              <Settings2 className="size-4" /> <span className="hidden sm:inline">Settings</span>
            </Button>
            <Button variant="primary" onClick={() => setIsCreating(true)} disabled={missingKey}>
              <Plus className="size-4" /> New pod
            </Button>
          </div>
        }
      />
      {missingKey ? null : <PodStats prefix={prefix} pods={pods.data} />}
      <div className="grid gap-6">
        <Card>
          <CardHeader
            title="Pods"
            hint={pods.data ? `${list.length} ${list.length === 1 ? 'pod' : 'pods'}` : undefined}
            action={pods.isFetching && pods.data ? <Badge tone="active">Refreshing</Badge> : null}
          />
          {missingKey ? (
            <MissingKey prefix={prefix} />
          ) : (
            <ListBody loading={pods.isLoading} error={pods.error} isEmpty={!list.length} empty={<NoPods onCreate={() => setIsCreating(true)} />}>
              <PodsTable prefix={prefix} pods={list} open={setDialog} />
            </ListBody>
          )}
        </Card>
        {missingKey ? null : <UpcomingSessions prefix={prefix} pods={list} open={setDialog} />}
      </div>

      {isCreating ? <NewPodDialog prefix={prefix} onClose={() => setIsCreating(false)} /> : null}
      {isEditingSettings ? <GodfatherSettingsDialog prefix={prefix} onClose={() => setIsEditingSettings(false)} /> : null}
      {dialog ? <OpenDialog prefix={prefix} dialog={dialog} pods={list} setDialog={setDialog} /> : null}
    </>
  );
}

function PodStats({ prefix, pods }: { prefix: string; pods: Pod[] | undefined }) {
  const overview = useOverview(prefix);
  const upcoming = overview.data?.sections.godfather.sessions.length ?? '-';
  if (!pods) {
    return (
      <StatGrid className="mb-6">
        <Stat label="Pods" value="-" />
        <Stat label="Running" value="-" />
        <Stat label="Spend while running" value="-" />
        <Stat label="Upcoming sessions" value={upcoming} />
      </StatGrid>
    );
  }
  const running = pods.filter((pod) => pod.status === 'RUNNING');
  const spend = running.reduce((sum, pod) => sum + (Number(pod.cost_per_hour) || 0), 0);
  return (
    <StatGrid className="mb-6">
      <Stat label="Pods" value={pods.length} />
      <Stat label="Running" value={running.length} sub={`${pods.length - running.length} stopped`} />
      <Stat label="Spend while running" value={costLabel(spend) ?? '-'} />
      <Stat label="Upcoming sessions" value={upcoming} />
    </StatGrid>
  );
}

function MissingKey({ prefix }: { prefix: string }) {
  return (
    <EmptyState
      icon={KeyRound}
      title="Connect a hosting provider"
      action={
        <LinkButton variant="primary" to={`/${prefix}/explore?tab=integrations`}>
          Connect
        </LinkButton>
      }
    >
      Pods run on the org's own RunPod account.
    </EmptyState>
  );
}

function NoPods({ onCreate }: { onCreate: () => void }) {
  return (
    <EmptyState
      icon={Cpu}
      title="No pods yet"
      action={
        <Button variant="primary" onClick={onCreate}>
          <Plus className="size-4" /> New pod
        </Button>
      }
    >
      Create a pod for a workshop or a project team.
    </EmptyState>
  );
}

// The dialog of one pod. It follows the latest copy of the pod from the list.
function OpenDialog({
  prefix,
  dialog,
  pods,
  setDialog,
}: {
  prefix: string;
  dialog: PodDialog;
  pods: Pod[];
  setDialog: (dialog: PodDialog | null) => void;
}) {
  const pod = pods.find((candidate) => candidate.id === dialog.pod.id) ?? dialog.pod;
  const props = { prefix, pod, onClose: () => setDialog(null) };
  switch (dialog.kind) {
    case 'access':
      return <AccessDialog key={pod.id} {...props} />;
    case 'members':
      return <PodMembersDialog {...props} onEditAccess={() => setDialog({ kind: 'access', pod })} />;
    case 'setup':
      return <MemberSetupDialog key={pod.id} {...props} />;
    case 'sessions':
      return <SessionsDialog {...props} />;
    case 'files':
      return <FilesDialog {...props} />;
    case 'terminate':
      return <TerminateDialog {...props} />;
  }
}
