// The scopes of one integration, and the repos or tools the token is limited to.
import { IntegrationIcon } from '../../../components/integration-icons';
import { Badge, Field, Input } from '../../../components/ui';
import type { TokenIntegration } from '../../../lib/types';
import type { TokenLimits } from '../use-tokens';
import { ScopeBox } from './scope-box';
import type { ScopeChoice } from './use-scope-choice';

// What the officer typed for each limit, by limitKey().
export type LimitTexts = Record<string, string>;

// What each limit takes, with an example.
const LIMIT_HINTS: Record<string, { label: string; placeholder: string; hint: string }> = {
  repos: {
    label: 'Repos',
    placeholder: 'my-org/website, my-org/*',
    hint: 'Calls may act only on these repos. Leave empty for every repo the key can reach.',
  },
  tools: {
    label: 'Tools',
    placeholder: 'github.*issue*, github.get_file_contents',
    hint: 'Only tools whose names match. Leave empty for all tools the scopes give.',
  },
};

export function IntegrationScopes({
  integration,
  descriptions,
  choice,
  limitTexts,
  setLimitTexts,
}: {
  integration: TokenIntegration;
  descriptions: Record<string, string>;
  choice: ScopeChoice;
  limitTexts: LimitTexts;
  setLimitTexts: (texts: LimitTexts) => void;
}) {
  return (
    <fieldset className="space-y-2">
      <legend className="mb-2 flex items-center gap-2 text-sm">
        <IntegrationIcon name={integration.key} className="size-4" />
        {integration.title}
        {integration.connected ? null : <Badge tone="warn">Not connected</Badge>}
      </legend>
      {integration.scopes.length ? (
        <div className="divide-y divide-line rounded-lg border border-line">
          {integration.scopes.map((scope) => (
            <ScopeBox
              key={scope}
              scope={scope}
              description={descriptions[scope] ?? ''}
              choice={choice}
              isDisabled={!integration.connected}
              tools={toolLine(integration, scope)}
            />
          ))}
        </div>
      ) : (
        <NoTools integration={integration} />
      )}
      {choice.hasAny(integration.scopes) ? (
        <div className="mt-3 grid gap-5 sm:grid-cols-2">
          {integration.limits.map((limit) => {
            const key = limitKey(integration, limit);
            return (
              <LimitField key={key} limit={limit} value={limitTexts[key] ?? ''} onChange={(text) => setLimitTexts({ ...limitTexts, [key]: text })} />
            );
          })}
        </div>
      ) : null}
    </fieldset>
  );
}

function LimitField({ limit, value, onChange }: { limit: string; value: string; onChange: (text: string) => void }) {
  const { label, placeholder, hint } = LIMIT_HINTS[limit] ?? { label: limit, placeholder: '', hint: '' };
  return (
    <Field label={label} hint={hint}>
      <Input value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} />
    </Field>
  );
}

function NoTools({ integration }: { integration: TokenIntegration }) {
  const usedBy = (integration.used_by ?? []).filter((name) => name !== 'integrations');
  return <p className="text-xs text-muted">No agent tools.{usedBy.length ? ` Platform uses it for ${usedBy.join(', ')}.` : ''}</p>;
}

// The limits of the integrations that the token has a scope of. An empty field limits nothing.
export function buildLimits(integrations: TokenIntegration[], choice: ScopeChoice, limitTexts: LimitTexts): TokenLimits {
  const limits: TokenLimits = {};
  for (const integration of integrations) {
    if (!choice.hasAny(integration.scopes)) continue;
    for (const limit of integration.limits) {
      const values = parseList(limitTexts[limitKey(integration, limit)] ?? '');
      if (values.length) limits[integration.key] = { ...limits[integration.key], [limit]: values };
    }
  }
  return limits;
}

const limitKey = (integration: TokenIntegration, limit: string) => `${integration.key}.${limit}`;

// Commas, spaces and new lines all separate the values.
const parseList = (text: string): string[] => text.split(/[\s,]+/).filter(Boolean);

// The tools a scope of an integration gives, as one line.
function toolLine(integration: TokenIntegration, scope: string): string | undefined {
  const tools = integration.tools?.[scope] ?? [];
  if (tools.length) return tools.map(withoutPrefix).join(' · ');
  if (!integration.remote) return undefined;
  return scope.endsWith(':read')
    ? `The read-only tools of ${integration.title}'s MCP server`
    : `The other tools of ${integration.title}'s MCP server`;
}

// github.get_me reads as get_me.
const withoutPrefix = (tool: string) => tool.split('.').slice(1).join('.');
