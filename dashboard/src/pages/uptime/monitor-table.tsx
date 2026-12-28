// The table of monitors: the state, the last checks as bars, the uptime, and the switch and buttons of each one.
import { Pencil, Play } from 'lucide-react';
import { Button, cx, DeleteButton, Dot, Switch, Table, Td, Th, Tr } from '../../components/ui';
import { type Tone, timeAgo } from '../../lib/format';
import type { UptimeCheck, UptimeMonitor } from '../../lib/types';
import type { useMonitorActions } from './use-monitors';

// The number of checks in the bar of each monitor. The API sends the same number.
const BAR_CHECKS = 30;

type Actions = ReturnType<typeof useMonitorActions>;
type TableProps = { monitors: UptimeMonitor[]; actions: Actions; onEdit: (monitor: UptimeMonitor) => void };

export function MonitorTable({ monitors, actions, onEdit }: TableProps) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Monitor</Th>
          <Th className="hidden lg:table-cell">Last {BAR_CHECKS} checks</Th>
          <Th className="text-right">24 h</Th>
          <Th className="hidden text-right sm:table-cell">7 days</Th>
          <Th className="hidden text-right md:table-cell">Latency</Th>
          <Th className="w-0" />
        </tr>
      </thead>
      <tbody>
        {monitors.map((monitor) => (
          <MonitorRow key={monitor.id} monitor={monitor} actions={actions} onEdit={() => onEdit(monitor)} />
        ))}
      </tbody>
    </Table>
  );
}

function MonitorRow({ monitor, actions, onEdit }: { monitor: UptimeMonitor; actions: Actions; onEdit: () => void }) {
  const { toggle, check, remove } = actions;
  const { name, last_check: lastCheck } = monitor;
  return (
    <Tr>
      <Td className="max-w-0 min-w-48">
        <div className="flex items-center gap-2.5">
          <Dot tone={monitorTone(monitor)} />
          <div className="min-w-0">
            <div className="truncate text-sm font-medium">{name}</div>
            <div className="truncate text-xs text-muted">
              <MonitorDetail monitor={monitor} />
            </div>
          </div>
        </div>
      </Td>
      <Td className="hidden lg:table-cell">
        <CheckBar checks={monitor.recent} />
      </Td>
      <Td className="text-right tabular-nums">{percent(monitor.uptime_24h)}</Td>
      <Td className="hidden text-right tabular-nums sm:table-cell">{percent(monitor.uptime_7d)}</Td>
      <Td className="hidden text-right text-muted tabular-nums md:table-cell">
        {lastCheck?.latency_ms != null ? `${lastCheck.latency_ms} ms` : '-'}
      </Td>
      <Td>
        <div className="flex items-center justify-end gap-1">
          <Switch checked={monitor.enabled} onChange={() => toggle.mutate(monitor)} label={`Monitor ${name} on`} />
          <Button variant="ghost" size="icon" title="Check now" aria-label={`Check ${name} now`} disabled={check.isPending} onClick={() => check.mutate(monitor)}>
            <Play className="size-4" />
          </Button>
          <Button variant="ghost" size="icon" title="Edit" aria-label={`Edit ${name}`} onClick={onEdit}>
            <Pencil className="size-4" />
          </Button>
          <DeleteButton label={`Delete ${name}`} question={`Delete monitor ${name} and its checks?`} onDelete={() => remove.mutate(monitor)} />
        </div>
      </Td>
    </Tr>
  );
}

// The line under the name: the reason it is down, else what it checks.
function MonitorDetail({ monitor }: { monitor: UptimeMonitor }) {
  if (!monitor.enabled) return 'Paused';
  if (monitor.state === 'down' && monitor.last_check?.error) return <span className="text-bad">{monitor.last_check.error}</span>;
  return <span className="font-mono">{monitor.target_kind === 'app' ? `app ${monitor.target}` : monitor.target}</span>;
}

// The last checks as small bars, oldest on the left. Empty slots fill the left side.
function CheckBar({ checks }: { checks: UptimeCheck[] }) {
  const emptySlots = Math.max(0, BAR_CHECKS - checks.length);
  const upCount = checks.filter((check) => check.up).length;
  return (
    <div className="flex h-6 items-stretch gap-[2px]" role="img" aria-label={`${upCount} of ${checks.length} recent checks up`}>
      {Array.from({ length: emptySlots }, (_, index) => (
        <span key={`empty-${index}`} className="w-1.5 rounded-[2px] bg-panel-2" />
      ))}
      {checks.map((check, index) => (
        <span
          key={`${check.checked_at}-${index}`}
          title={checkLabel(check)}
          className={cx('w-1.5 rounded-[2px]', check.up ? 'bg-ok/80' : 'bg-bad')}
        />
      ))}
    </div>
  );
}

// The tooltip of one bar, such as "Down 5m ago: 503, 210 ms".
function checkLabel(check: UptimeCheck): string {
  const result = check.up ? 'Up' : 'Down';
  const detail = check.error ?? (check.status_code ? `${check.status_code}` : '');
  const latency = check.latency_ms !== null ? `, ${check.latency_ms} ms` : '';
  return `${result} ${timeAgo(check.checked_at)}${detail ? `: ${detail}` : ''}${latency}`;
}

function monitorTone(monitor: UptimeMonitor): Tone {
  if (!monitor.enabled) return 'muted';
  if (monitor.state === 'up') return 'ok';
  if (monitor.state === 'down') return 'bad';
  return 'warn';
}

const percent = (value: number | null) => (value === null ? '-' : `${Number(value.toFixed(2))}%`);
