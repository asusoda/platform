// Edits the limits of one org. Each limit follows the default, has its own number, or has no limit.
import { type FormEvent, useState } from 'react';
import { UseBar } from '../../../components/limits';
import { Badge, Button, FormActions, Input, Mono, Select } from '../../../components/ui';
import { limitText } from '../../../lib/limits';
import type { LimitChange, LimitRow, OrgLimits } from '../../../lib/types';
import { useSaveLimits } from './use-limits';

type Mode = 'default' | 'number' | 'none';
type LimitDraft = { mode: Mode; text: string };

export function LimitsForm({ orgLimits, onClose }: { orgLimits: OrgLimits; onClose: () => void }) {
  const limits = [...orgLimits.limits].sort(byModule);
  const [drafts, setDrafts] = useState<Record<string, LimitDraft>>(() =>
    Object.fromEntries(limits.map((limit) => [limit.key, toDraft(limit)])),
  );
  const save = useSaveLimits(orgLimits.org.id, onClose);
  const changes = buildChanges(limits, drafts);
  const changeCount = Object.keys(changes).length;
  const isValid = Object.values(drafts).every((draft) => draft.mode !== 'number' || isCount(draft.text));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(changes);
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <div className="max-h-[60vh] space-y-4 overflow-y-auto pr-1">
        {limits.map((limit) => (
          <LimitField
            key={limit.key}
            limit={limit}
            draft={drafts[limit.key]}
            onChange={(draft) => setDrafts({ ...drafts, [limit.key]: draft })}
          />
        ))}
      </div>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!isValid || !changeCount || save.isPending}>
          {changeCount ? `Save ${changeCount} ${changeCount === 1 ? 'change' : 'changes'}` : 'Save'}
        </Button>
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

type FieldProps = { limit: LimitRow; draft: LimitDraft; onChange: (draft: LimitDraft) => void };

function LimitField({ limit, draft, onChange }: FieldProps) {
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,16rem)] sm:items-start">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span className="truncate text-sm font-medium">{limit.label}</span>
          {limit.enabled ? null : <Badge>Feature off</Badge>}
        </div>
        <Mono className="truncate">{limit.key}</Mono>
        <UseBar row={limit} className="mt-1.5" />
      </div>
      <div className="flex gap-2">
        <Select
          value={draft.mode}
          onChange={(event) => onChange({ ...draft, mode: event.target.value as Mode })}
          aria-label={`How to set ${limit.label}`}
        >
          <option value="default">Default ({limitText(limit.default, '', limit.window)})</option>
          <option value="number">Number</option>
          <option value="none">No limit</option>
        </Select>
        {draft.mode === 'number' ? (
          <Input
            inputMode="numeric"
            value={draft.text}
            onChange={(event) => onChange({ ...draft, text: event.target.value.trim() })}
            aria-invalid={!isCount(draft.text)}
            aria-label={`${limit.label}, ${limit.unit || 'value'}`}
            className="w-28"
          />
        ) : null}
      </div>
    </div>
  );
}

// The limits of features that are on come first, then by module, then by label.
function byModule(first: LimitRow, second: LimitRow): number {
  return (
    Number(second.enabled) - Number(first.enabled) ||
    first.module.localeCompare(second.module) ||
    first.label.localeCompare(second.label)
  );
}

function toDraft(limit: LimitRow): LimitDraft {
  if (!limit.override) return { mode: 'default', text: limit.default === null ? '' : String(limit.default) };
  if (limit.value === null) return { mode: 'none', text: '' };
  return { mode: 'number', text: String(limit.value) };
}

// Only the limits whose draft differs from the saved value.
function buildChanges(limits: LimitRow[], drafts: Record<string, LimitDraft>): Record<string, LimitChange> {
  const changed = limits.filter((limit) => !isSame(toDraft(limit), drafts[limit.key]));
  return Object.fromEntries(changed.map((limit) => [limit.key, toChange(drafts[limit.key])]));
}

// The text counts only in number mode. In the other modes it is left over from before.
function isSame(saved: LimitDraft, draft: LimitDraft): boolean {
  return draft.mode === saved.mode && (draft.mode !== 'number' || draft.text === saved.text);
}

function toChange({ mode, text }: LimitDraft): LimitChange {
  if (mode === 'default') return 'default';
  if (mode === 'none') return null;
  return Number(text);
}

const isCount = (text: string) => /^\d{1,13}$/.test(text);
