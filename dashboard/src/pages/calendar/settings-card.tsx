// The settings of the sync, and what its last run said.
import { CalendarPlus } from 'lucide-react';
import { Badge, Button, Card, CardHeader, ErrorNote } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import type { CalendarSettings } from '../../lib/types';
import { CalendarForm } from './calendar-form';
import { useCreateCalendar } from './use-calendar';

export function SettingsCard({ orgId, prefix, saved }: { orgId: number; prefix: string; saved: CalendarSettings }) {
  // the form reads the saved values only when it starts. so a new calendar or a saved schedule gives it a new key.
  const formKey = `${orgId}-${saved.google_calendar_id}-${saved.sync_cron}-${saved.calendar_sync_enabled}`;
  return (
    <Card>
      <CardHeader title="Settings" action={<SyncBadge saved={saved} />} />
      <SyncProblem saved={saved} />
      {saved.google_calendar_id ? null : <CreateCalendar prefix={prefix} orgId={orgId} />}
      <CalendarForm key={formKey} orgId={orgId} saved={saved} />
    </Card>
  );
}

function SyncBadge({ saved }: { saved: CalendarSettings }) {
  if (saved.last_error) return <Badge tone="bad">Sync failed</Badge>;
  if (!saved.last_sync_at) return <Badge tone="muted">Never synced</Badge>;
  return <Badge tone="ok">{`Synced ${timeAgo(saved.last_sync_at)}`}</Badge>;
}

// The reason the last sync failed and the Notion properties it found missing.
export function SyncProblem({ saved }: { saved: CalendarSettings }) {
  if (!saved.last_error && !saved.missing_properties.length) return null;
  return (
    <div className="space-y-2 border-b border-line px-4 py-3 text-sm" role={saved.last_error ? 'alert' : 'status'}>
      {saved.last_error ? (
        <p className="text-bad">
          {saved.last_error}
          {saved.last_attempt_at ? <span className="text-muted"> · {timeAgo(saved.last_attempt_at)}</span> : null}
        </p>
      ) : null}
      {saved.missing_properties.length ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-muted">Missing in Notion</span>
          {saved.missing_properties.map((property) => (
            <Badge key={property} tone="warn">
              {property}
            </Badge>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function CreateCalendar({ prefix, orgId }: { prefix: string; orgId: number }) {
  const create = useCreateCalendar(prefix, orgId);
  return (
    <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
      <p className="min-w-0 flex-1 text-sm text-muted">
        No Google calendar is set. The server can make one with the org's Google service account.
      </p>
      <Button onClick={() => create.mutate()} disabled={create.isPending}>
        <CalendarPlus className="size-4" /> Create calendar
      </Button>
      {create.error ? <ErrorNote error={create.error} /> : null}
    </div>
  );
}
