// One row for each token: name, kind, scopes and limits, last use, and Revoke.
import { Badge, Code, DeleteButton, Mono, Table, Td, Th, Tr } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import type { MachineToken } from '../../lib/types';

export function TokenTable({ tokens, onRevoke }: { tokens: MachineToken[]; onRevoke: (id: number) => void }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Name</Th>
          <Th className="hidden md:table-cell">Token</Th>
          <Th className="hidden lg:table-cell">Last used</Th>
          <Th>
            <span className="sr-only">Actions</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {tokens.map((token) => (
          <TokenRow key={token.id} token={token} onRevoke={() => onRevoke(token.id)} />
        ))}
      </tbody>
    </Table>
  );
}

function TokenRow({ token, onRevoke }: { token: MachineToken; onRevoke: () => void }) {
  return (
    <Tr>
      <Td className="w-full max-w-0 py-3">
        <div className="flex items-center gap-2">
          <span className="truncate font-medium">{token.name}</span>
          <Badge>{token.kind}</Badge>
        </div>
        <div className="mt-1.5 flex flex-wrap gap-1">
          {[...token.scopes, ...limitLines(token)].map((line) => (
            <Code key={line} className="text-muted">
              {line}
            </Code>
          ))}
        </div>
      </Td>
      <Td className="hidden whitespace-nowrap md:table-cell">
        <Mono>{token.display}…</Mono>
      </Td>
      <Td className="hidden text-xs whitespace-nowrap text-muted tabular-nums lg:table-cell">{timeAgo(token.last_used_at)}</Td>
      <Td className="text-right">
        <DeleteButton
          title="Revoke"
          label={`Revoke ${token.name}`}
          question={`Revoke ${token.name}? Anything using it stops working.`}
          onDelete={onRevoke}
        />
      </Td>
    </Tr>
  );
}

// Such as "github repos: my-org/website, my-org/docs".
function limitLines(token: MachineToken): string[] {
  return Object.entries(token.limits ?? {}).flatMap(([integration, limits]) =>
    Object.entries(limits).map(([name, values]) => `${integration} ${name}: ${values.join(', ')}`),
  );
}
