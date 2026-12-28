// One scope with its checkbox, a read, write or admin tag, and what it gives.
import { IntegrationIcon } from '../../../components/integration-icons';
import { Tooltip } from '../../../components/tooltip';
import { Badge, Checkbox, cx } from '../../../components/ui';
import type { TokenIntegration } from '../../../lib/types';
import type { ScopeChoice } from './use-scope-choice';

export function ScopeBox({
  scope,
  description,
  choice,
  uses = [],
  integrations = [],
  isDisabled = false,
  isAdmin = false,
  tools,
}: {
  scope: string;
  description: string;
  choice: ScopeChoice;
  // The integrations that the scope calls for the agent
  uses?: string[];
  integrations?: TokenIntegration[];
  isDisabled?: boolean;
  // The scope gives tokens, secrets, keys or the access tokens of members
  isAdmin?: boolean;
  // The tools the scope gives, shown under the description
  tools?: string;
}) {
  const isOn = choice.has(scope);
  return (
    <label
      className={cx(
        'flex items-start gap-3 px-3 py-2.5 text-sm transition-colors',
        isDisabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer hover:bg-panel-2/50',
      )}
    >
      <Checkbox checked={isOn} onChange={() => !isDisabled && choice.choose([scope], !isOn)} label={scope} className="mt-0.5" />
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-1.5">
          <span className="font-mono text-xs">{scope}</span>
          <ScopeTag scope={scope} isAdmin={isAdmin} />
        </span>
        <span className="mt-0.5 block text-xs text-muted">{description}</span>
        {tools ? <span className="mt-1 block font-mono text-[11px] leading-relaxed text-muted">{tools}</span> : null}
      </span>
      {uses.length ? <UsedIntegrations keys={uses} integrations={integrations} /> : null}
    </label>
  );
}

// Read scopes change nothing. Admin scopes give access to other things, so they get a stronger tag.
function ScopeTag({ scope, isAdmin }: { scope: string; isAdmin: boolean }) {
  if (isAdmin) return <Badge tone="bad">admin</Badge>;
  if (scope.endsWith(':read')) return <Badge tone="ok">read</Badge>;
  return <Badge tone="warn">write</Badge>;
}

function UsedIntegrations({ keys, integrations }: { keys: string[]; integrations: TokenIntegration[] }) {
  const names = joinTitles(keys, integrations);
  return (
    <Tooltip label={`Uses ${names} with the org's keys`} side="top">
      <span className="flex shrink-0 items-center gap-1 text-muted" aria-label={`Uses ${names}`}>
        {keys.map((key) => (
          <IntegrationIcon key={key} name={key} className="size-3.5" />
        ))}
      </span>
    </Tooltip>
  );
}

// Such as "GitHub, Notion and RunPod".
function joinTitles(keys: string[], integrations: TokenIntegration[]): string {
  const titles = keys.map((key) => integrations.find((integration) => integration.key === key)?.title ?? key);
  if (titles.length < 2) return titles[0] ?? '';
  return `${titles.slice(0, -1).join(', ')} and ${titles.at(-1)}`;
}
