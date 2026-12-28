// The apps the deployment owns on This server. Orgs subscribe to them on the Shared tab of Explore.
import { Boxes, KeyRound, Plus, Rocket, RotateCcw } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, CardError, Dialog, EmptyState, ListBody, Mono, PageHeader, Table, Td, Th, Tr } from '../../../components/ui';
import { deployTone } from '../../../lib/format';
import type { SharedAppAdmin } from '../../../lib/types';
import { DeployForm, RegisterForm, SecretForm } from './forms';
import { useRollBackApp, useSharedApps } from './use-shared-apps';

// The dialog that is open, and the app it is about.
type Opened = { kind: 'register' } | { kind: 'deploy' | 'secrets'; app: SharedAppAdmin } | null;

export function SharedAppsPage() {
  const [opened, setOpened] = useState<Opened>(null);
  const { data, error, isLoading } = useSharedApps();
  const rollBack = useRollBackApp();
  const shownError = error ?? rollBack.error;
  return (
    <>
      <PageHeader
        action={
          <Button onClick={() => setOpened({ kind: 'register' })}>
            <Plus className="size-4" /> Register
          </Button>
        }
      />
      <Card>
        {shownError ? <CardError error={shownError} /> : null}
        <ListBody
          loading={isLoading}
          rows={2}
          isEmpty={!data?.apps.length}
          empty={data ? <EmptyState icon={Boxes} title="No shared apps" /> : null}
        >
          <Table>
            <thead>
              <tr>
                <Th>App</Th>
                <Th className="hidden sm:table-cell">Tag</Th>
                <Th>Status</Th>
                <Th className="hidden md:table-cell">Orgs</Th>
                <Th>
                  <span className="sr-only">Actions</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {data?.apps.map((app) => (
                <AppRow
                  key={app.name}
                  app={app}
                  isBusy={rollBack.isPending}
                  onDeploy={() => setOpened({ kind: 'deploy', app })}
                  onRollBack={() => rollBack.mutate(app.name)}
                  onSecrets={() => setOpened({ kind: 'secrets', app })}
                />
              ))}
            </tbody>
          </Table>
        </ListBody>
        <AppDialogs opened={opened} onClose={() => setOpened(null)} />
      </Card>
    </>
  );
}

type RowProps = { app: SharedAppAdmin; isBusy: boolean; onDeploy: () => void; onRollBack: () => void; onSecrets: () => void };

function AppRow({ app, isBusy, onDeploy, onRollBack, onSecrets }: RowProps) {
  const status = app.latest_deployment?.status;
  return (
    <Tr>
      <Td className="w-full max-w-0">
        <div className="truncate font-medium">{app.name}</div>
        <Mono className="block truncate">{app.url ?? `shared-${app.name}`}</Mono>
      </Td>
      <Td className="hidden sm:table-cell">
        <Mono className="text-fg">{app.current_tag ?? '-'}</Mono>
      </Td>
      <Td>
        <Badge tone={status ? deployTone(status) : 'muted'}>{status ?? 'not deployed'}</Badge>
      </Td>
      <Td className="hidden text-muted tabular-nums md:table-cell">{app.subscribers}</Td>
      <Td>
        <div className="flex justify-end gap-1">
          <Button variant="ghost" size="icon" title="Deploy" aria-label={`Deploy ${app.name}`} onClick={onDeploy}>
            <Rocket className="size-4" />
          </Button>
          <Button variant="ghost" size="icon" title="Roll back" aria-label={`Roll back ${app.name}`} disabled={isBusy} onClick={onRollBack}>
            <RotateCcw className="size-4" />
          </Button>
          <Button variant="ghost" size="icon" title="Secrets" aria-label={`Secrets of ${app.name}`} onClick={onSecrets}>
            <KeyRound className="size-4" />
          </Button>
        </div>
      </Td>
    </Tr>
  );
}

function AppDialogs({ opened, onClose }: { opened: Opened; onClose: () => void }) {
  const toDeploy = opened?.kind === 'deploy' ? opened.app : null;
  const toKey = opened?.kind === 'secrets' ? opened.app : null;
  return (
    <>
      <Dialog open={opened?.kind === 'register'} onClose={onClose} title="Register shared app" wide>
        <RegisterForm onDone={onClose} />
      </Dialog>
      <Dialog open={toDeploy !== null} onClose={onClose} title={toDeploy ? `Deploy ${toDeploy.name}` : ''}>
        {toDeploy ? <DeployForm app={toDeploy} onDone={onClose} /> : null}
      </Dialog>
      <Dialog open={toKey !== null} onClose={onClose} title={toKey ? `Secret of ${toKey.name}` : ''}>
        {toKey ? <SecretForm app={toKey} onDone={onClose} /> : null}
      </Dialog>
    </>
  );
}
