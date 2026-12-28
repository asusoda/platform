// The environment variables of a new pod: one row for each, with a name and a value.
import { Plus, X } from 'lucide-react';
import { useState } from 'react';
import { Button, cx, Input } from '../../../components/ui';
import { type EnvRow, RESERVED_PREFIX } from './draft';

export function EnvFields({ rows, problem, onChange }: { rows: EnvRow[]; problem: string | null; onChange: (rows: EnvRow[]) => void }) {
  const [nextKey, setNextKey] = useState(1);
  const add = () => {
    onChange([...rows, { key: nextKey, name: '', value: '' }]);
    setNextKey(nextKey + 1);
  };
  const edit = (key: number, change: Partial<EnvRow>) => onChange(rows.map((row) => (row.key === key ? { ...row, ...change } : row)));
  const remove = (key: number) => onChange(rows.filter((row) => row.key !== key));
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-medium">Environment variables</legend>
      {rows.length ? (
        <div className="mb-2 space-y-2">
          {rows.map((row) => (
            <div key={row.key} className="flex gap-2">
              <Input
                aria-label="Variable name"
                placeholder="HF_HOME"
                value={row.name}
                onChange={(event) => edit(row.key, { name: event.target.value })}
                aria-invalid={row.name.trim().startsWith(RESERVED_PREFIX)}
                className="font-mono text-xs"
              />
              <Input
                aria-label="Variable value"
                placeholder="/workspace/hf"
                value={row.value}
                onChange={(event) => edit(row.key, { value: event.target.value })}
                className="font-mono text-xs"
              />
              <Button type="button" variant="ghost" size="icon" aria-label={`Remove ${row.name || 'variable'}`} onClick={() => remove(row.key)}>
                <X className="size-4" />
              </Button>
            </div>
          ))}
        </div>
      ) : null}
      <Button type="button" onClick={add}>
        <Plus className="size-4" /> Add variable
      </Button>
      <p className={cx('mt-1.5 text-xs', problem ? 'text-bad' : 'text-muted')}>
        {problem ?? `Values are passed to the pod as is. Names starting with ${RESERVED_PREFIX} are reserved.`}
      </p>
    </fieldset>
  );
}
