// The settings of the daily question: the channel, the role to ping, and the time.
import type { ChangeEvent, FormEvent } from 'react';
import { Button, Field, FormActions, Input } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import type { LeetCodeSettings } from '../../lib/types';
import { type LeetCodeRequest, useSaveLeetCode } from './use-leetcode';

type LeetCodeDraft = { channel: string; role: string; time: string };

// The checks save_settings makes on the server.
const isSnowflake = (value: string) => !value || /^[0-9]{5,25}$/.test(value);
const isTime = (value: string) => !value || /^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(value);

export function LeetCodeForm({ orgId, saved }: { orgId: number; saved: LeetCodeSettings }) {
  const initial = toDraft(saved);
  const { draft, setTrimmed } = useDraft<LeetCodeDraft>(initial);
  const save = useSaveLeetCode(orgId);
  const isChanged = draft.channel !== initial.channel || draft.role !== initial.role || draft.time !== initial.time;
  const isValid = isSnowflake(draft.channel) && isSnowflake(draft.role) && isTime(draft.time);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(buildSettings(draft));
  };
  return (
    <form className="space-y-5 p-4" onSubmit={submit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <SnowflakeField label="Channel ID" hint="Empty turns the post off." value={draft.channel} onChange={setTrimmed('channel')} />
        <SnowflakeField label="Role to ping" hint="Optional." value={draft.role} onChange={setTrimmed('role')} />
        <Field label="Daily time" hint="Server time. Empty means 09:00.">
          <Input type="time" value={draft.time} onChange={setTrimmed('time')} aria-invalid={!isTime(draft.time)} className="tabular-nums" />
        </Field>
      </div>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!isChanged || !isValid || save.isPending}>
          Save LeetCode
        </Button>
        {save.isSuccess && !isChanged ? <span className="text-xs text-muted">Saved</span> : null}
      </FormActions>
    </form>
  );
}

type SnowflakeProps = { label: string; hint: string; value: string; onChange: (event: ChangeEvent<HTMLInputElement>) => void };

// A Discord id: digits only, or empty.
function SnowflakeField({ label, hint, value, onChange }: SnowflakeProps) {
  const isValid = isSnowflake(value);
  return (
    <Field label={label} hint={isValid ? hint : 'Must be a Discord ID (digits only).'}>
      <Input
        value={value}
        onChange={onChange}
        inputMode="numeric"
        placeholder="1290000000000000000"
        className="font-mono"
        aria-invalid={!isValid}
      />
    </Field>
  );
}

const toDraft = (saved: LeetCodeSettings): LeetCodeDraft => ({
  channel: saved.channel_id ?? '',
  role: saved.role_ping ?? '',
  time: saved.daily_time ?? '',
});

const buildSettings = (draft: LeetCodeDraft): LeetCodeRequest => ({
  channel_id: draft.channel || null,
  role_ping: draft.role || null,
  daily_time: draft.time || null,
});
