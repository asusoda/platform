// The sign-in that lets agents use the service's own MCP server as the person who signs in.
import { LogIn } from 'lucide-react';
import { Badge, BusyIcon, Button, ErrorNote } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import type { Integration, OAuthState } from '../../lib/types';
import { useAgentSignIn, useAgentSignOut } from './use-integration';

export function AgentSignIn({ prefix, integration, state }: { prefix: string; integration: Integration; state: OAuthState }) {
  const signIn = useAgentSignIn(prefix, integration);
  const signOut = useAgentSignOut(prefix, integration);
  return (
    <div className="mx-4 mb-3 rounded-md border border-line px-3 py-2.5 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-fg">Agent sign-in</span>
        {state.connected ? <Badge tone="ok">Signed in</Badge> : null}
        <span className="ml-auto flex gap-2">
          {state.connected ? (
            <Button variant="ghost" disabled={signOut.isPending} onClick={() => signOut.mutate()}>
              Sign out
            </Button>
          ) : (
            <Button variant="secondary" disabled={Boolean(state.blocked) || signIn.isPending} onClick={() => signIn.mutate()}>
              <BusyIcon isBusy={signIn.isPending} icon={LogIn} className="size-3.5" /> Sign in with {state.title}
            </Button>
          )}
        </span>
      </div>
      <p className="mt-1 text-muted">{stateText(state)}</p>
      {signIn.error ? <ErrorNote error={signIn.error} /> : null}
      {signOut.error ? <ErrorNote error={signOut.error} /> : null}
    </div>
  );
}

function stateText(state: OAuthState): string {
  if (!state.connected) {
    return state.blocked ?? `Sign in to give agents the tools of ${state.title}'s own MCP server, acting as you.`;
  }
  const person = state.connected_by ? ` (${state.connected_by})` : '';
  const time = state.connected_at ? `, ${timeAgo(state.connected_at)}` : '';
  return `Agents use ${state.title}'s own MCP tools as the person who signed in${person}${time}.`;
}
