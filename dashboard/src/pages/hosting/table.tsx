// One row for each app, with its last deploy. A click opens the app.
import { ChevronRight, ExternalLink } from 'lucide-react';
import type { MouseEvent } from 'react';
import { Badge, cx, Dot, Mono, Table, Td, TextButton, Th, Tr } from '../../components/ui';
import { deployTone, timeAgo } from '../../lib/format';
import type { App, AppDeployment, HostingProvider } from '../../lib/types';
import { providerTitle } from './providers';
import { actorLabel, DEFAULT_MANIFEST_PATH } from './shared';

export function AppTable({ apps, providers, onOpen }: { apps: App[]; providers?: HostingProvider[]; onOpen: (name: string) => void }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>App</Th>
          <Th className="hidden lg:table-cell">Provider</Th>
          <Th className="hidden sm:table-cell">Tag</Th>
          <Th>Status</Th>
          <Th className="hidden md:table-cell">Last deploy</Th>
          <Th>
            <span className="sr-only">Open</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {apps.map((app) => (
          <AppRow key={app.name} app={app} host={providerTitle(providers, app.provider ?? app.host)} onOpen={() => onOpen(app.name)} />
        ))}
      </tbody>
    </Table>
  );
}

function AppRow({ app, host, onOpen }: { app: App; host: string; onOpen: () => void }) {
  const latest = app.latest_deployment;
  const tone = deployTone(latest?.status ?? null);
  // The row opens the app too, so a click on the name must not count twice
  const openFromName = (event: MouseEvent) => {
    event.stopPropagation();
    onOpen();
  };
  return (
    <Tr className="cursor-pointer" onClick={onOpen}>
      <Td className="w-full max-w-0">
        <div className="flex items-center gap-2.5">
          <Dot tone={tone} />
          <div className="min-w-0">
            <TextButton tone="strong" className="block max-w-full truncate" onClick={openFromName}>
              {app.name}
            </TextButton>
            {app.url ? <AppLink url={app.url} /> : null}
            <div className={cx('truncate text-xs', latest?.error ? 'text-bad' : 'text-muted')}>{detailLine(app)}</div>
          </div>
        </div>
      </Td>
      <Td className="hidden lg:table-cell">
        <Badge>{host}</Badge>
      </Td>
      <Td className="hidden max-w-40 sm:table-cell">
        <Mono className="block truncate text-fg">{app.current_tag ?? '-'}</Mono>
      </Td>
      <Td>
        <Badge tone={tone}>{latest?.status ?? 'not deployed'}</Badge>
      </Td>
      <Td className="hidden text-xs whitespace-nowrap text-muted tabular-nums md:table-cell">
        {latest ? <LastDeploy deployment={latest} /> : 'never'}
      </Td>
      <Td className="w-8 pl-0 text-muted">
        <ChevronRight className="size-4" />
      </Td>
    </Tr>
  );
}

function AppLink({ url }: { url: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      onClick={(event) => event.stopPropagation()}
      className="inline-flex max-w-full items-center gap-1 truncate text-xs text-muted hover:text-fg hover:underline"
    >
      {new URL(url).host}
      <ExternalLink className="size-3 shrink-0" />
    </a>
  );
}

function LastDeploy({ deployment }: { deployment: AppDeployment }) {
  return (
    <>
      {timeAgo(deployment.started_at)}
      {deployment.actor ? <span className="text-muted/70"> · {actorLabel(deployment.actor)}</span> : null}
    </>
  );
}

// Why the last deploy failed, else what the app is, else where its manifest is.
function detailLine(app: App): string {
  const latest = app.latest_deployment;
  if (latest?.status === 'failed' && latest.error) return latest.error;
  if (app.description) return app.description;
  if (!app.repo) return 'inline manifest';
  const hasOwnPath = app.manifest_path && app.manifest_path !== DEFAULT_MANIFEST_PATH;
  return hasOwnPath ? `${app.repo} · ${app.manifest_path}` : app.repo;
}
