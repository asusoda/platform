// The Connections page: how an agent connects, the org's tokens, and the tool groups they can reach.
import { Bot, KeyRound, Plus } from 'lucide-react';
import { useState } from 'react';
import { CopyField } from '../../components/copy-field';
import { Button, Card, CardHeader, Dialog, DocsLink, EmptyState, ErrorAbove, ListBody, PageHeader } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { NewToken } from './new-token';
import { TokenTable } from './token-table';
import { ToolGroupsCard } from './tool-groups';
import { type TokenList, useRevokeToken, useTokens } from './use-tokens';

export function ConnectionsPage() {
  const { org } = useCurrentOrg();
  const [isAdding, setIsAdding] = useState(false);
  const list = useTokens(org?.id);
  const revoke = useRevokeToken(org?.id);
  const tokens = list.data?.tokens ?? [];
  const agents = tokens.filter((token) => token.kind === 'oauth');
  const services = tokens.filter((token) => token.kind !== 'oauth');
  const isLoading = list.isLoading || !org;
  return (
    <>
      <PageHeader />
      <ErrorAbove error={list.error} />
      <ConnectCard mcp={list.data?.mcp} />
      <Card className="mt-6">
        <CardHeader title="Agents" hint="Clients that signed in with OAuth." />
        <ListBody loading={isLoading} isEmpty={!agents.length} empty={<EmptyState icon={Bot} title="No agents connected" />}>
          <TokenTable tokens={agents} onRevoke={revoke.mutate} />
        </ListBody>
      </Card>
      <Card className="mt-6">
        <CardHeader
          title="For services"
          hint="Tokens for bots, CI jobs and scripts."
          action={
            <Button onClick={() => setIsAdding(true)} disabled={!list.data}>
              <Plus className="size-4" /> New token
            </Button>
          }
        />
        <ListBody loading={isLoading} isEmpty={!services.length} empty={<EmptyState icon={KeyRound} title="No service tokens" />}>
          <TokenTable tokens={services} onRevoke={revoke.mutate} />
        </ListBody>
      </Card>
      {org ? <ToolGroupsCard prefix={org.prefix} /> : null}
      <Dialog open={isAdding} onClose={() => setIsAdding(false)} title="New service token" wide>
        {isAdding && org && list.data ? <NewToken orgId={org.id} list={list.data} onDone={() => setIsAdding(false)} /> : null}
      </Dialog>
    </>
  );
}

// How an agent connects: add the MCP server URL to the client and sign in with Discord.
function ConnectCard({ mcp }: { mcp?: TokenList['mcp'] }) {
  return (
    <Card>
      <CardHeader title="Connect an agent" hint="Claude, Cursor or any MCP client." />
      <div className="space-y-3 px-4 py-3 text-sm">
        <CopyField value={mcp?.url ?? '/mcp on port 8001'} canCopy={Boolean(mcp?.url)} label="MCP server URL" copyLabel="Copy server URL" />
        <div className="flex items-center justify-between gap-3 text-xs text-muted">
          <span>{mcp?.oauth ? 'Add the URL to the client and sign in with Discord.' : 'Sign-in for MCP clients is off on this server.'}</span>
          <DocsLink page="codebase/authentication#oauth-for-mcp-clients" className="-my-1.5 shrink-0" />
        </div>
      </div>
    </Card>
  );
}
