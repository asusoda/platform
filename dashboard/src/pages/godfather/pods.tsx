// The table of pods. A row shows one pod, with its most used actions as buttons and the others in a menu.
import {
  CalendarClock,
  FilePlus2,
  FolderOpen,
  KeyRound,
  type LucideIcon,
  Play,
  RefreshCcw,
  RotateCw,
  ShieldCheck,
  Square,
  Trash2,
  Users,
} from 'lucide-react';
import { Badge, BusyIcon, Button, Dot, Mono, Table, Td, TextButton, Th, Tr } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import type { HostingProvider, Pod } from '../../lib/types';
import { providerTitle, useProviders } from '../hosting/providers';
import { type PodCommands, usePodCommands } from './pod-commands';
import { MenuItem, MenuSeparator, RowMenu } from './row-menu';
import { costLabel, machineLabel, statusLabel, statusTone } from './shared';

export type PodDialog = { kind: 'access' | 'members' | 'sessions' | 'files' | 'setup' | 'terminate'; pod: Pod };

type OpenDialog = (dialog: PodDialog) => void;

export function PodsTable({ prefix, pods, open }: { prefix: string; pods: Pod[]; open: OpenDialog }) {
  const providers = useProviders(prefix);
  return (
    <Table>
      <thead>
        <tr>
          <Th>Name</Th>
          <Th className="hidden sm:table-cell">Pod ID</Th>
          <Th>Status</Th>
          <Th className="hidden xl:table-cell">Provider</Th>
          <Th className="hidden md:table-cell">Machine</Th>
          <Th className="hidden text-right lg:table-cell">Cost</Th>
          <Th className="hidden lg:table-cell">Access</Th>
          <Th>
            <span className="sr-only">Actions</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {pods.map((pod) => (
          <PodRow key={pod.id} prefix={prefix} pod={pod} open={open} providers={providers.data} />
        ))}
      </tbody>
    </Table>
  );
}

function PodRow({ prefix, pod, open, providers }: { prefix: string; pod: Pod; open: OpenDialog; providers?: HostingProvider[] }) {
  const commands = usePodCommands(prefix, pod);
  const machine = machineLabel(pod.machine);
  return (
    <Tr>
      <Td className="w-full max-w-0 py-3">
        <PodName pod={pod} commands={commands} />
      </Td>
      <Td className="hidden whitespace-nowrap sm:table-cell">
        <Mono>{pod.id}</Mono>
      </Td>
      <Td className="whitespace-nowrap">
        <StatusBadge status={pod.status} />
      </Td>
      <Td className="hidden whitespace-nowrap xl:table-cell">
        <Badge>{providerTitle(providers, pod.provider)}</Badge>
      </Td>
      <Td className="hidden max-w-48 truncate text-sm md:table-cell" title={machine ?? undefined}>
        {machine ?? <span className="text-muted">-</span>}
      </Td>
      <Td className="hidden text-right text-xs whitespace-nowrap text-muted tabular-nums lg:table-cell">{costLabel(pod.cost_per_hour) ?? '-'}</Td>
      <Td className="hidden whitespace-nowrap lg:table-cell">
        <div className="flex items-center gap-1">
          <AccessBadge pod={pod} />
          {pod.admin_enabled ? <Badge tone="warn">Pod admin</Badge> : null}
        </div>
      </Td>
      <Td className="py-2 pr-2 pl-0 sm:pl-4">
        <div className="flex items-center justify-end gap-1">
          <PowerButton pod={pod} commands={commands} />
          <DialogButton icon={FolderOpen} title="Files" label={`Files on ${pod.name}`} onClick={() => open({ kind: 'files', pod })} />
          <DialogButton icon={Users} title="Members" label={`Members of ${pod.name}`} onClick={() => open({ kind: 'members', pod })} />
          <DialogButton icon={CalendarClock} title="Sessions" label={`Sessions of ${pod.name}`} onClick={() => open({ kind: 'sessions', pod })} />
          <PodMenu pod={pod} commands={commands} open={open} />
        </div>
      </Td>
    </Tr>
  );
}

// The name, and under it what needs attention: an old image, or the error of the last command.
function PodName({ pod, commands }: { pod: Pod; commands: PodCommands }) {
  return (
    <>
      <div className="truncate font-medium">{pod.name}</div>
      <Mono className="block truncate sm:hidden">{pod.id}</Mono>
      <div className="mt-0.5 hidden truncate text-xs text-muted sm:block">{pod.created_at ? `created ${timeAgo(pod.created_at)}` : null}</div>
      {pod.image_current ? null : (
        <div className="mt-1 flex items-center gap-2">
          <Badge tone="warn">Old image</Badge>
          <TextButton tone="strong" className="text-xs" onClick={commands.recreate}>
            Recreate
          </TextButton>
        </div>
      )}
      {commands.error ? <div className="mt-1 truncate text-xs text-bad">{commands.error.message}</div> : null}
    </>
  );
}

function StatusBadge({ status }: { status: string | null }) {
  const tone = statusTone(status);
  return (
    <Badge tone={tone}>
      <Dot tone={tone} />
      {statusLabel(status)}
    </Badge>
  );
}

function AccessBadge({ pod }: { pod: Pod }) {
  if (pod.is_public) return <Badge tone="ok">All members</Badge>;
  if (!pod.allowed_users.length) return <Badge>Officers only</Badge>;
  return <Badge>{`${pod.allowed_users.length} listed`}</Badge>;
}

function PowerButton({ pod, commands }: { pod: Pod; commands: PodCommands }) {
  const { isRunning, isActing, togglePower } = commands;
  const verb = isRunning ? 'Stop' : 'Start';
  const Icon = isRunning ? Square : Play;
  return (
    <Button
      onClick={togglePower}
      disabled={isActing || pod.status === 'GONE'}
      aria-label={`${verb} ${pod.name}`}
      className="w-8 px-0 sm:w-auto sm:px-3"
    >
      <BusyIcon isBusy={isActing} icon={Icon} className="size-4 sm:size-3.5" />
      <span className="hidden sm:inline">{verb}</span>
    </Button>
  );
}

// A button of the row that opens a dialog. A phone has no room for it, so there the menu has the same entry.
function DialogButton({ icon: Icon, title, label, onClick }: { icon: LucideIcon; title: string; label: string; onClick: () => void }) {
  return (
    <Button variant="ghost" size="icon" className="max-sm:hidden" title={title} aria-label={label} onClick={onClick}>
      <Icon className="size-4" />
    </Button>
  );
}

function PodMenu({ pod, commands, open }: { pod: Pod; commands: PodCommands; open: OpenDialog }) {
  const { isRunning, isActing, isChangingAdmin } = commands;
  return (
    <RowMenu label={`More actions for ${pod.name}`}>
      {(close) => {
        // Closes the menu, then does the thing
        const pick = (run: () => void) => () => {
          close();
          run();
        };
        const openDialog = (kind: PodDialog['kind']) => pick(() => open({ kind, pod }));
        return (
          <>
            <MenuItem icon={FolderOpen} className="sm:hidden" onClick={openDialog('files')}>
              Files
            </MenuItem>
            <MenuItem icon={CalendarClock} className="sm:hidden" onClick={openDialog('sessions')}>
              Sessions
            </MenuItem>
            <MenuItem icon={Users} className="sm:hidden" onClick={openDialog('members')}>
              Members
            </MenuItem>
            <MenuItem icon={ShieldCheck} onClick={openDialog('access')}>
              Access
            </MenuItem>
            <MenuItem icon={FilePlus2} onClick={openDialog('setup')}>
              Member setup
            </MenuItem>
            <MenuItem icon={RotateCw} disabled={!isRunning || isActing} onClick={pick(commands.restart)}>
              Restart
            </MenuItem>
            <MenuItem icon={KeyRound} disabled={!pod.can_change_admin || isChangingAdmin} onClick={pick(commands.toggleAdmin)}>
              {pod.admin_enabled ? 'Turn off pod admin' : 'Turn on pod admin'}
            </MenuItem>
            <MenuItem icon={RefreshCcw} disabled={isActing} onClick={pick(commands.recreate)}>
              Recreate
            </MenuItem>
            <MenuSeparator />
            <MenuItem icon={Trash2} danger onClick={openDialog('terminate')}>
              Terminate
            </MenuItem>
          </>
        );
      }}
    </RowMenu>
  );
}
