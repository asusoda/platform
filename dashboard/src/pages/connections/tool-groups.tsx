// The tool groups the org's tokens can reach over MCP and /api/tools.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Button, Card, CardHeader, Checkbox, cx, ErrorNote, SkeletonRows } from '../../components/ui';
import { api, send } from '../../lib/api';
import type { ToolGroupLayer, ToolGroups } from '../../lib/types';

const LAYERS: { key: ToolGroupLayer; title: string }[] = [
  { key: 'base', title: 'Base' },
  { key: 'service', title: 'Services' },
  { key: 'module', title: 'Modules' },
];

// The groups that are allowed. null allows every group.
type Allowed = string[] | null;

export function ToolGroupsCard({ prefix }: { prefix: string }) {
  const groups = useToolGroups(prefix);
  // The officer's choice before Save; undefined means no change yet
  const [draft, setDraft] = useState<Allowed | undefined>(undefined);
  const save = useSaveToolGroups(prefix, () => setDraft(undefined));
  const hasChange = draft !== undefined;
  return (
    <Card className="mt-6">
      <CardHeader
        title="Tool groups"
        hint="What agents and tokens of this org can call."
        action={
          <Button variant="primary" disabled={!hasChange || save.isPending} onClick={() => save.mutate(draft ?? null)}>
            Save
          </Button>
        }
      />
      <ToolGroupsBody list={groups.data} error={groups.error} saveError={save.error} draft={draft} setDraft={setDraft} />
    </Card>
  );
}

function ToolGroupsBody({
  list,
  error,
  saveError,
  draft,
  setDraft,
}: {
  list?: ToolGroups;
  error: unknown;
  saveError: unknown;
  draft: Allowed | undefined;
  setDraft: (allowed: Allowed) => void;
}) {
  if (error) {
    return (
      <div className="px-4 py-3">
        <ErrorNote error={error} />
      </div>
    );
  }
  if (!list) return <SkeletonRows />;

  const allowed = draft === undefined ? list.allowed : draft;
  const isEveryAllowed = allowed === null;
  const allKeys = list.groups.map((group) => group.key);
  return (
    <div className="space-y-4 px-4 py-3 text-sm">
      <label className="flex cursor-pointer items-center gap-3">
        <Checkbox checked={isEveryAllowed} onChange={() => setDraft(isEveryAllowed ? allKeys : null)} label="Every group" />
        <span>Every group</span>
      </label>
      {LAYERS.map((layer) => (
        <LayerGroups
          key={layer.key}
          title={layer.title}
          groups={list.groups.filter((group) => group.layer === layer.key)}
          allowed={allowed}
          onToggle={(key) => setDraft(toggle(allowed ?? [], key))}
        />
      ))}
      {saveError ? <ErrorNote error={saveError} /> : null}
    </div>
  );
}

function LayerGroups({
  title,
  groups,
  allowed,
  onToggle,
}: {
  title: string;
  groups: ToolGroups['groups'];
  allowed: Allowed;
  onToggle: (key: string) => void;
}) {
  if (!groups.length) return null;
  const isEveryAllowed = allowed === null;
  return (
    <fieldset disabled={isEveryAllowed} className={cx('space-y-1.5', isEveryAllowed && 'opacity-60')}>
      <legend className="mb-1.5 text-xs font-medium text-muted">{title}</legend>
      <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 sm:grid-cols-3 lg:grid-cols-5">
        {groups.map((group) => (
          <label key={group.key} className={cx('flex items-center gap-2', isEveryAllowed ? 'cursor-not-allowed' : 'cursor-pointer')}>
            <Checkbox
              checked={isEveryAllowed || allowed.includes(group.key)}
              onChange={() => !isEveryAllowed && onToggle(group.key)}
              label={group.key}
            />
            <span className="font-mono text-xs">{group.key}</span>
            {group.tools !== null ? <span className="text-xs text-muted tabular-nums">{group.tools}</span> : null}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

const toggle = (keys: string[], key: string): string[] =>
  (keys.includes(key) ? keys.filter((other) => other !== key) : [...keys, key]).sort();

const toolGroupsPath = (prefix: string) => `/api/dashboard/${prefix}/tool-groups`;

export function useToolGroups(prefix: string) {
  return useQuery({ queryKey: ['tool-groups', prefix], queryFn: () => api<ToolGroups>(toolGroupsPath(prefix)) });
}

function useSaveToolGroups(prefix: string, onSaved: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (allowed: Allowed) => send<ToolGroups>(toolGroupsPath(prefix), 'PUT', { groups: allowed }),
    onSuccess: (saved) => {
      client.setQueryData(['tool-groups', prefix], saved);
      onSaved();
    },
  });
}
