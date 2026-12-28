// The table of Discord servers that have no org yet.
import { Plus, Server } from 'lucide-react';
import { OrgMark } from '../../../components/org-mark';
import { Button, EmptyState, Mono, Table, Td, Th, Tr } from '../../../components/ui';
import type { AvailableGuild } from '../../../lib/types';

export function GuildTable({ guilds, onAdd }: { guilds: AvailableGuild[]; onAdd: (guild: AvailableGuild) => void }) {
  if (!guilds.length) return <EmptyState icon={Server} title="Every server has an org" />;
  const hasCounts = guilds.some((guild) => typeof guild.member_count === 'number');
  return (
    <Table>
      <thead>
        <tr>
          <Th>Server</Th>
          <Th className="hidden md:table-cell">Server ID</Th>
          {hasCounts ? <Th className="hidden text-right sm:table-cell">Members</Th> : null}
          <Th>
            <span className="sr-only">Actions</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {guilds.map((guild) => (
          <Tr key={guild.id}>
            <Td className="w-full max-w-0 py-2.5">
              <div className="flex items-center gap-3">
                <OrgMark name={guild.name} logoUrl={guild.icon?.url} className="size-7" />
                <div className="min-w-0">
                  <span className="block truncate font-medium">{guild.name}</span>
                  <Mono className="block truncate md:hidden">{guild.id}</Mono>
                </div>
              </div>
            </Td>
            <Td className="hidden whitespace-nowrap md:table-cell">
              <Mono>{guild.id}</Mono>
            </Td>
            {hasCounts ? <Td className="hidden text-right text-muted tabular-nums sm:table-cell">{guild.member_count ?? '-'}</Td> : null}
            <Td className="text-right">
              <Button onClick={() => onAdd(guild)} aria-label={`Add ${guild.name} as an org`}>
                <Plus className="size-4" />
                <span className="hidden sm:inline">Add</span>
              </Button>
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
