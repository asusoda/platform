// The leaderboard: members by points, with a search. A click opens the member.
import type { UseQueryResult } from '@tanstack/react-query';
import { Users } from 'lucide-react';
import { useDeferredValue, useMemo, useState } from 'react';
import {
  Badge,
  Card,
  CardHeader,
  cx,
  EmptyState,
  ListBody,
  SearchInput,
  ShowMore,
  Table,
  Td,
  TextButton,
  Th,
  Tr,
  useShowMore,
} from '../../components/ui';
import { compact, timeAgo } from '../../lib/format';
import type { PointsMember } from '../../lib/types';
import type { MembersBody } from './queries';

export function MembersTab({ members, onOpen }: { members: UseQueryResult<MembersBody>; onOpen: (member: PointsMember) => void }) {
  const [text, setText] = useState('');
  // A slow list must not slow down the typing, so the search follows a moment later
  const search = useDeferredValue(text.trim().toLowerCase());
  const ranked = useMemo(() => rankMembers(members.data?.users ?? []), [members.data]);
  const matching = useMemo(() => ranked.filter((row) => row.searchText.includes(search)), [ranked, search]);
  const page = useShowMore(matching, search);
  return (
    <Card>
      <CardHeader title="Leaderboard" />
      <div className="border-b border-line p-3">
        <SearchInput value={text} onChange={(event) => setText(event.target.value)} placeholder="Find a member" aria-label="Find a member" />
      </div>
      <ListBody
        error={members.error}
        loading={members.isLoading}
        rows={6}
        isEmpty={!matching.length}
        empty={
          <EmptyState icon={Users} title={search ? 'No member matches' : 'No members yet'}>
            {search ? 'Try a name, email or username.' : 'Members join through the Discord server, the store or a check-in upload.'}
          </EmptyState>
        }
      >
        <Table>
          <thead>
            <tr>
              <Th className="w-12 pr-0">#</Th>
              <Th>Member</Th>
              <Th className="text-right">Points</Th>
              <Th className="hidden md:table-cell">Discord</Th>
              <Th className="hidden text-right sm:table-cell">Joined</Th>
            </tr>
          </thead>
          <tbody>
            {page.shown.map(({ member, rank }) => (
              <MemberRow key={member.id} member={member} rank={rank} onOpen={() => onOpen(member)} />
            ))}
          </tbody>
        </Table>
        <ShowMore list={page} noun="members" />
      </ListBody>
    </Card>
  );
}

function MemberRow({ member, rank, onOpen }: { member: PointsMember; rank: number; onOpen: () => void }) {
  return (
    <Tr>
      <Td className="pr-0 text-xs text-muted tabular-nums">{rank}</Td>
      <Td className="w-full max-w-0">
        <TextButton tone="row" onClick={onOpen}>
          <span className="block truncate font-medium">{member.name ?? member.username ?? 'No name'}</span>
          <span className="block truncate text-xs text-muted">{member.email ?? member.username ?? member.uuid}</span>
        </TextButton>
      </Td>
      <Td className={cx('text-right font-medium tabular-nums', member.points < 0 && 'text-bad')}>{compact(member.points)}</Td>
      <Td className="hidden md:table-cell">
        <Badge tone={member.discord_linked ? 'ok' : 'muted'}>{member.discord_linked ? 'linked' : 'not linked'}</Badge>
      </Td>
      <Td className="hidden text-right text-xs whitespace-nowrap text-muted sm:table-cell">{timeAgo(member.joined_at)}</Td>
    </Tr>
  );
}

// Most points first, then by name. searchText is the lowercase text that a search looks in.
function rankMembers(members: PointsMember[]) {
  return [...members]
    .sort((first, second) => second.points - first.points || (first.name ?? '').localeCompare(second.name ?? ''))
    .map((member, index) => ({
      member,
      rank: index + 1,
      searchText: [member.name, member.email, member.username].filter(Boolean).join(' ').toLowerCase(),
    }));
}
