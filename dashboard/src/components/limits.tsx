// How much of its limits an org uses.
import { count } from '../lib/format';
import { limitText, limitTone, per, share } from '../lib/limits';
import type { LimitRow } from '../lib/types';
import { Badge, cx, Mono, Table, Td, Th, Tr } from './ui';

const BAR_TONE = { ok: 'bg-ok', warn: 'bg-warn', bad: 'bg-bad', muted: 'bg-line', active: 'bg-info' } as const;

// A bar of what the org uses of one limit, with the numbers under it.
export function UseBar({ row, className }: { row: LimitRow; className?: string }) {
  return (
    <div className={cx('min-w-0', className)}>
      <div className="h-1.5 overflow-hidden rounded-full bg-panel-2" aria-hidden>
        <div className={cx('h-full rounded-full', BAR_TONE[limitTone(row)])} style={{ width: `${Math.round((share(row) ?? 0) * 100)}%` }} />
      </div>
      <div className="mt-1 text-xs text-muted tabular-nums">
        {usageText(row)}
      </div>
    </div>
  );
}

// Such as "12 of 100 calls a minute", or "12 calls a minute, no limit".
function usageText(row: LimitRow): string {
  if (row.value === null) return `${[count(row.used), row.unit, per(row.window)].filter(Boolean).join(' ')}, no limit`;
  return `${count(row.used)} of ${limitText(row.value, row.unit, row.window)}`;
}

// Each limit of an org and what the org uses of it.
export function LimitTable({ rows }: { rows: LimitRow[] }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Limit</Th>
          <Th className="w-1/2">Use</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <Tr key={row.key}>
            <Td className="max-w-0">
              <div className="truncate font-medium">{row.label}</div>
              <div className="flex items-center gap-2">
                <Mono className="truncate">{row.key}</Mono>
                {row.override ? <Badge tone="active">Set for this org</Badge> : null}
              </div>
            </Td>
            <Td>
              <UseBar row={row} />
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
