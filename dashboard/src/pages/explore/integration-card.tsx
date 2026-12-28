// One integration: whether it is connected, what uses it, a test call, and the form for its keys.
import { BookOpen, PlugZap } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { IntegrationIcon } from '../../components/integration-icons';
import { Badge, BusyIcon, Button, Card, cx, Dialog, ErrorNote } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import { docsPage } from '../../lib/links';
import type { Integration, IntegrationTest, OAuthState } from '../../lib/types';
import { AgentSignIn } from './agent-sign-in';
import { KeysForm } from './keys-form';
import { useTestIntegration } from './use-integration';

type CardProps = {
  prefix: string;
  integration: Integration;
  // False while the server has no SECRETS_KEY.
  canSave: boolean;
  // Only a service with its own MCP server has a sign-in for agents.
  oauth?: OAuthState;
};

export function IntegrationCard({ prefix, integration, canSave, oauth }: CardProps) {
  const [isEditing, setIsEditing] = useState(false);
  const test = useTestIntegration(prefix, integration);
  const close = () => setIsEditing(false);
  return (
    <Card className="flex flex-col">
      <div className="flex items-start gap-3 p-4">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line bg-panel-2/60">
          <IntegrationIcon name={integration.key} className="size-[18px]" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold">{integration.title}</h3>
            <span title={keysNote(integration) || undefined}>
              <StateBadge integration={integration} />
            </span>
          </div>
          <p className="mt-1 line-clamp-2 text-sm text-pretty text-muted">{integration.description}</p>
        </div>
      </div>
      <UsedBy prefix={prefix} integration={integration} />
      {oauth ? <AgentSignIn prefix={prefix} integration={integration} state={oauth} /> : null}
      <TestResult result={test.data} error={test.error} />
      <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-line px-4 py-3">
        {integration.editable ? (
          <Button variant={integration.source === 'org' ? 'secondary' : 'primary'} disabled={!canSave} onClick={() => setIsEditing(true)}>
            <PlugZap className="size-4" /> {integration.source === 'org' ? 'Edit keys' : 'Connect'}
          </Button>
        ) : null}
        {integration.testable ? (
          <Button variant="ghost" disabled={test.isPending} onClick={() => test.mutate()}>
            <BusyIcon isBusy={test.isPending} /> Test
          </Button>
        ) : null}
        {integration.docs ? (
          <a
            href={docsPage(integration.docs)}
            target="_blank"
            rel="noreferrer"
            className="ml-auto flex items-center gap-1 text-xs text-muted transition-colors hover:text-fg"
          >
            <BookOpen className="size-3.5" /> Docs
          </a>
        ) : null}
      </div>
      <Dialog open={isEditing} onClose={close} title={`Connect ${integration.title}`} description="Secret keys are never shown again.">
        <KeysForm prefix={prefix} integration={integration} onDone={close} />
      </Dialog>
    </Card>
  );
}

function StateBadge({ integration }: { integration: Integration }) {
  if (integration.source === 'org') return <Badge tone="ok">Connected</Badge>;
  if (integration.source === 'deployment') return <Badge tone="active">Platform's key</Badge>;
  return <Badge tone="warn">Not connected</Badge>;
}

// The tooltip of the badge: whose key is in use, the limits it counts against, and when the org saved its own.
function keysNote(integration: Integration): string {
  const notes: string[] = [];
  if (integration.source === 'deployment') {
    if (integration.editable) notes.push("Platform's shared key is in use. Save your own to replace it.");
    const limits = integration.metered_by.map((limit) => limit.label.toLowerCase());
    if (limits.length) notes.push(`Counts against: ${limits.join(', ')}.`);
  }
  const savedTimes = integration.fields.flatMap((field) => (field.set && field.updated_at ? [field.updated_at] : [])).sort();
  const lastSaved = savedTimes.at(-1);
  if (lastSaved) notes.push(`Saved ${timeAgo(lastSaved)}.`);
  return notes.join(' ');
}

// The module names the API sends, with their label and dashboard page.
const MODULES: Record<string, { label: string; path?: string }> = {
  mcp: { label: 'MCP', path: 'connections' },
  auth: { label: 'Sign-in' },
  calendar: { label: 'Calendar sync', path: 'calendar' },
  godfather: { label: 'Godfather', path: 'godfather' },
  dashboard: { label: 'Activity', path: 'activity' },
  games: { label: 'Games' },
  knowledge: { label: 'Knowledge', path: 'knowledge' },
  leetcode: { label: 'LeetCode', path: 'leetcode' },
  runpod: { label: 'Hosting', path: 'hosting' },
};

// Links to the features that use the integration and the ones it unlocks. A feature that is off opens on Explore.
function UsedBy({ prefix, integration }: { prefix: string; integration: Integration }) {
  const users = listUsers(integration);
  if (!users.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5 px-4 pb-3 text-xs text-muted">
      Used by
      {users.map((user) => (
        <Link
          key={user.label}
          to={`/${prefix}/${user.path}`}
          className="rounded-md border border-line px-1.5 py-0.5 text-fg transition-colors hover:bg-panel-2"
        >
          {user.label}
        </Link>
      ))}
    </div>
  );
}

function listUsers(integration: Integration): { label: string; path: string }[] {
  const active = integration.used_by.map((name) => ({ label: MODULES[name]?.label ?? name, path: MODULES[name]?.path ?? 'explore' }));
  const unlocked = (integration.unlocks ?? []).map((title) => ({ label: title, path: 'explore' }));
  // A feature can be in both lists. The first one wins, because it has the better link.
  const byLabel = new Map<string, { label: string; path: string }>();
  for (const user of [...active, ...unlocked]) {
    if (!byLabel.has(user.label)) byLabel.set(user.label, user);
  }
  return [...byLabel.values()];
}

function TestResult({ result, error }: { result?: IntegrationTest; error: unknown }) {
  return (
    <>
      {result ? (
        <div
          className={cx('mx-4 mb-3 animate-in rounded-md px-3 py-2 text-xs', result.ok ? 'bg-ok/10 text-ok' : 'bg-bad/10 text-bad')}
          role="status"
        >
          {result.message}
        </div>
      ) : null}
      {error ? (
        <div className="mx-4 mb-3">
          <ErrorNote error={error} />
        </div>
      ) : null}
    </>
  );
}
