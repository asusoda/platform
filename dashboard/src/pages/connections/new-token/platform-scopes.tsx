// The scopes of Platform itself: the presets, and groups of scopes that open and close.
import { ChevronDown } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Checkbox, cx, Segmented } from '../../../components/ui';
import type { ScopeGroup, ScopePreset, TokenList } from '../use-tokens';
import { ScopeBox } from './scope-box';
import type { ScopeChoice } from './use-scope-choice';

export function PlatformScopes({ list, choice }: { list: TokenList; choice: ScopeChoice }) {
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});
  const groups = platformGroups(list);

  // A preset opens each group where it chooses a scope, so the officer sees what it chose
  const pickPreset = (scopes: string[]) => {
    choice.replace(scopes);
    const opened = groups.filter((group) => group.scopes.some((scope) => scopes.includes(scope)));
    setOpenGroups({ ...openGroups, ...Object.fromEntries(opened.map((group) => [group.title, true])) });
  };

  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-medium">Platform scopes</legend>
      <PresetBar presets={choosablePresets(list, choice)} total={choice.withoutLocked(Object.keys(list.scopes)).length} choice={choice} onPick={pickPreset} />
      <p className="mb-2 text-xs text-muted">Presets leave out the admin scopes.</p>
      <div className="divide-y divide-line rounded-lg border border-line">
        {groups.map((group) => (
          <ScopeGroupBox
            key={group.title}
            group={group}
            choice={choice}
            isOpen={openGroups[group.title] ?? false}
            onOpen={(isOpen) => setOpenGroups({ ...openGroups, [group.title]: isOpen })}
          >
            {group.scopes.map((scope) => (
              <ScopeBox
                key={scope}
                scope={scope}
                description={list.scopes[scope] ?? ''}
                choice={choice}
                uses={list.uses?.[scope]}
                integrations={list.integrations}
                isAdmin={list.admin?.includes(scope)}
              />
            ))}
          </ScopeGroupBox>
        ))}
      </div>
    </fieldset>
  );
}

// One button for each preset, and None. The button of the preset that matches the chosen scopes is pressed.
function PresetBar({
  presets,
  total,
  choice,
  onPick,
}: {
  presets: ScopePreset[];
  total: number;
  choice: ScopeChoice;
  onPick: (scopes: string[]) => void;
}) {
  const options = [...presets, { key: 'none', label: 'None', scopes: [] }];
  return (
    <div className="mb-2 flex flex-wrap items-center gap-3">
      <Segmented
        label="Presets"
        onChange={(key) => onPick(options.find((preset) => preset.key === key)?.scopes ?? [])}
        options={options.map((preset) => ({ value: preset.key, pressed: choice.isExactly(preset.scopes), label: <PresetLabel preset={preset} /> }))}
      />
      <span className="text-xs text-muted tabular-nums">
        {choice.chosen.length} of {total} scopes chosen
      </span>
    </div>
  );
}

function PresetLabel({ preset }: { preset: ScopePreset }) {
  return (
    <>
      {preset.label}
      {preset.scopes.length ? <span className="ml-1 text-muted tabular-nums">{preset.scopes.length}</span> : null}
    </>
  );
}

// A group of scopes that opens and closes. The box in the header chooses or clears every scope of the group.
function ScopeGroupBox({
  group,
  choice,
  isOpen,
  onOpen,
  children,
}: {
  group: ScopeGroup;
  choice: ScopeChoice;
  isOpen: boolean;
  onOpen: (isOpen: boolean) => void;
  children: ReactNode;
}) {
  const chosenCount = group.scopes.filter(choice.has).length;
  const isEveryChosen = chosenCount === group.scopes.length;
  return (
    <div>
      <div className="flex items-center gap-3 px-3 py-2 text-sm">
        <Checkbox
          checked={isEveryChosen}
          mixed={chosenCount > 0 && !isEveryChosen}
          onChange={() => choice.choose(group.scopes, !isEveryChosen)}
          label={`Every ${group.title} scope`}
        />
        <button
          type="button"
          aria-expanded={isOpen}
          onClick={() => onOpen(!isOpen)}
          className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 text-left"
        >
          <span className="font-medium">{group.title}</span>
          <span className="text-xs text-muted tabular-nums">
            {chosenCount} of {group.scopes.length}
          </span>
          <ChevronDown className={cx('ml-auto size-4 text-muted transition-transform', isOpen && 'rotate-180')} />
        </button>
      </div>
      {isOpen ? <div className="divide-y divide-line border-t border-line bg-panel-2/30">{children}</div> : null}
    </div>
  );
}

// An API without groups gets one group with every scope that no integration owns.
function platformGroups(list: TokenList): ScopeGroup[] {
  if (list.groups?.length) return list.groups;
  const integrationScopes = new Set(list.integrations.flatMap((integration) => integration.scopes));
  return [{ title: 'Platform', scopes: Object.keys(list.scopes).filter((scope) => !integrationScopes.has(scope)) }];
}

// An API without presets gets one preset with every scope.
function choosablePresets(list: TokenList, choice: ScopeChoice): ScopePreset[] {
  const presets = list.presets?.length ? list.presets : [{ key: 'all', label: 'All', scopes: Object.keys(list.scopes) }];
  return presets.map((preset) => ({ ...preset, scopes: choice.withoutLocked(preset.scopes) }));
}
