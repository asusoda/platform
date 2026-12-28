// The audit log as a list: the action, who did it, and when.
import { History } from 'lucide-react';
import { type Tone, timeAgo } from '../lib/format';
import type { AuditEntry } from '../lib/types';
import { Dot, EmptyState } from './ui';

export function ActivityList({ entries, empty, showOrg = false }: { entries: AuditEntry[]; empty: string; showOrg?: boolean }) {
  if (!entries.length) return <EmptyState icon={History}>{empty}</EmptyState>;
  return (
    <ul>
      {entries.map((entry) => (
        <li key={entry.id} className="cv-row flex items-start gap-3 border-b border-line px-4 py-3 last:border-0">
          <span className="mt-1.5">
            <Dot tone={entryTone(entry)} />
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate font-mono text-xs">{entry.action}</div>
            <div className="mt-0.5 truncate text-xs text-muted">
              {showOrg ? `${entry.org ?? 'no org'} · ` : ''}
              {actorText(entry)}
              {entry.status ? ` · ${entry.status}` : ''}
            </div>
          </div>
          <span className="shrink-0 text-xs text-muted tabular-nums">{timeAgo(entry.created_at)}</span>
        </li>
      ))}
    </ul>
  );
}

function entryTone(entry: AuditEntry): Tone {
  return entry.details?.result === 'failed' || (entry.status ?? 0) >= 400 ? 'bad' : 'ok';
}

// Who did it, or how a job ended.
function actorText(entry: AuditEntry): string {
  if (entry.actor_kind === 'job') return String(entry.details?.result ?? 'ran');
  if (!entry.actor_kind) return entry.source;
  return entry.actor_id ? `${entry.actor_kind} ${entry.actor_id}` : entry.actor_kind;
}
