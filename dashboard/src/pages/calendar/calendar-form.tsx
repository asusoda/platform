// The form of the sync: the Notion database it reads, the Google calendar it writes to, and when it runs.
import type { FormEvent } from 'react';
import { Button, Field, FormActions, Input, Select } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import type { CalendarSettings } from '../../lib/types';
import { buildSchedule, PRESETS, savedSchedule } from './schedule';
import { type CalendarRequest, useSaveCalendar } from './use-calendar';

type CalendarDraft = { notion: string; google: string; schedule: string; cron: string };

export function CalendarForm({ orgId, saved }: { orgId: number; saved: CalendarSettings }) {
  const initial = toDraft(saved);
  const { draft, set, setTrimmed } = useDraft<CalendarDraft>(initial);
  const save = useSaveCalendar(orgId);
  const isChanged = (Object.keys(initial) as (keyof CalendarDraft)[]).some((key) => draft[key] !== initial[key]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(buildCalendar(draft));
  };
  return (
    <form className="space-y-5 p-4" onSubmit={submit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Notion database ID" hint="The events database the sync reads.">
          <Input value={draft.notion} onChange={setTrimmed('notion')} placeholder="1a2b3c4d5e6f..." className="font-mono" spellCheck={false} />
        </Field>
        <Field label="Google calendar ID" hint="The calendar the sync writes to.">
          <Input
            value={draft.google}
            onChange={setTrimmed('google')}
            placeholder="abc123@group.calendar.google.com"
            className="font-mono"
            spellCheck={false}
          />
        </Field>
        <Field label="Sync schedule" hint={draft.schedule === 'default' ? `Cron ${saved.default_sync_cron}, server time.` : 'Server time.'}>
          <Select value={draft.schedule} onChange={set('schedule')}>
            {PRESETS.map((preset) => (
              <option key={preset.value} value={preset.value}>
                {preset.label}
              </option>
            ))}
          </Select>
        </Field>
        {draft.schedule === 'custom' ? (
          <Field label="Cron" hint="Minute, hour, day, month, weekday.">
            <Input value={draft.cron} onChange={set('cron')} placeholder="0 6 * * *" className="font-mono" spellCheck={false} required />
          </Field>
        ) : null}
      </div>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!isChanged || save.isPending}>
          Save calendar
        </Button>
        {save.isSuccess && !isChanged ? <span className="text-xs text-muted">Saved</span> : null}
      </FormActions>
    </form>
  );
}

const toDraft = (saved: CalendarSettings): CalendarDraft => ({
  notion: saved.notion_database_id ?? '',
  google: saved.google_calendar_id ?? '',
  ...savedSchedule(saved),
});

const buildCalendar = (draft: CalendarDraft): CalendarRequest => ({
  notion_database_id: draft.notion || null,
  google_calendar_id: draft.google || null,
  ...buildSchedule(draft.schedule, draft.cron),
});
