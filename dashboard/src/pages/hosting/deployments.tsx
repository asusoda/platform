// The deployment history of an app, newest first.
import { GitBranch, Rocket } from 'lucide-react';
import { Badge, Card, EmptyState, Mono, Table, Td, Th, Tr } from '../../components/ui';
import { deployTone, duration, timeAgo } from '../../lib/format';
import type { AppDeployment, AppDetail } from '../../lib/types';
import { actorLabel } from './shared';

export function Deployments({ app }: { app: AppDetail }) {
  if (!app.deployments.length) {
    return (
      <Card>
        <EmptyState icon={Rocket} title="No deployments">
          Deploy a tag here, or from CI with an apps:deploy token.
        </EmptyState>
      </Card>
    );
  }
  // The same tag can be deployed twice, and only the newest of them is the current one.
  const current = app.deployments.find((deployment) => deployment.tag === app.current_tag);
  return (
    <Card>
      <Table>
        <thead>
          <tr>
            <Th>Tag</Th>
            <Th>Status</Th>
            <Th className="hidden md:table-cell">Actor</Th>
            <Th className="hidden sm:table-cell">Started</Th>
            <Th className="hidden lg:table-cell">Took</Th>
          </tr>
        </thead>
        <tbody>
          {app.deployments.map((deployment) => (
            <DeploymentRow key={deployment.id} deployment={deployment} isCurrent={deployment.id === current?.id} />
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

function DeploymentRow({ deployment, isCurrent }: { deployment: AppDeployment; isCurrent: boolean }) {
  return (
    <Tr>
      <Td className="w-full max-w-0 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <Mono className="truncate text-fg" title={deployment.tag}>
            {deployment.tag}
          </Mono>
          {isCurrent ? <Badge>current</Badge> : null}
        </div>
        <ErrorOrRef deployment={deployment} />
      </Td>
      <Td>
        <Badge tone={deployTone(deployment.status)}>{deployment.status}</Badge>
      </Td>
      <Td className="hidden max-w-40 md:table-cell">
        <Mono className="block truncate" title={deployment.actor ?? undefined}>
          {actorLabel(deployment.actor)}
        </Mono>
      </Td>
      <Td className="hidden text-xs whitespace-nowrap text-muted tabular-nums sm:table-cell">{timeAgo(deployment.started_at)}</Td>
      <Td className="hidden text-xs whitespace-nowrap text-muted tabular-nums lg:table-cell">{tookText(deployment)}</Td>
    </Tr>
  );
}

// Under the tag: why the deployment failed, else the commit or branch of its manifest.
function ErrorOrRef({ deployment }: { deployment: AppDeployment }) {
  if (deployment.error) {
    return (
      <div className="mt-0.5 truncate text-xs text-bad" title={deployment.error}>
        {deployment.error}
      </div>
    );
  }
  if (!deployment.manifest_ref) return null;
  return (
    <div className="mt-0.5 flex items-center gap-1 truncate text-xs text-muted">
      <GitBranch className="size-3 shrink-0" />
      <span className="truncate font-mono">{deployment.manifest_ref}</span>
    </div>
  );
}

function tookText({ started_at, finished_at, status }: AppDeployment): string {
  if (started_at && finished_at) return duration(started_at, finished_at);
  return status === 'deploying' ? 'running' : '-';
}
