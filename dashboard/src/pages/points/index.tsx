// The Points page: the totals, the leaderboard and the events, and the dialogs that change them.
import { CalendarCheck, Coins, Plus, RefreshCw, Upload, UserPlus, Users } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router';
import { TabBar, useTabParam } from '../../components/tabs';
import { Button, Notice, PageHeader, Stat, StatGrid } from '../../components/ui';
import { compact } from '../../lib/format';
import { useCurrentOrg } from '../../lib/org';
import type { PointEntry, PointsMember } from '../../lib/types';
import { AwardDialog } from './award';
import { DiscordSyncDialog } from './discord-sync';
import { entryCount, givenIn30Days, groupByEvent } from './entries';
import { EventsTab } from './events';
import { ImportProgress } from './import-progress';
import { MemberDrawer } from './member-drawer';
import { MemberDialog } from './member-form';
import { MembersTab } from './members';
import { isImportRunning, memberKey, type MembersBody, usePointsEntries, usePointsImports, usePointsMembers } from './queries';
import { UploadDialog } from './upload';

const TABS = [
  { id: 'members', label: 'Members' },
  { id: 'events', label: 'Events' },
] as const;

// The dialog that is open. member is null for a new member, and award starts with a member or with an empty field.
type OpenDialog = { kind: 'award'; member: string } | { kind: 'upload' } | { kind: 'discord' } | { kind: 'member'; member: PointsMember | null };

export function PointsPage() {
  const { prefix } = useCurrentOrg();
  const [tab, setTab] = useTabParam(TABS);
  const [dialog, setDialog] = useState<OpenDialog | null>(null);
  const members = usePointsMembers(prefix);
  const entries = usePointsEntries(prefix);
  const list = members.data?.users ?? [];
  const [viewed, setViewed] = useViewedMember(list);
  const groups = useMemo(() => groupByEvent(entries.data ?? []), [entries.data]);
  const closeDialog = () => setDialog(null);
  return (
    <>
      <PageHeader action={<PointsActions onOpen={setDialog} />} />
      <RunningImport prefix={prefix} />
      <PointsStats members={members.data} entries={entries.data} eventCount={groups.length} />
      <TabBar label="Points" tabs={TABS} value={tab} onChange={setTab} />
      {tab === 'events' ? (
        <EventsTab prefix={prefix} groups={groups} members={list} loading={entries.isLoading} error={entries.error} />
      ) : (
        <MembersTab members={members} onOpen={setViewed} />
      )}
      <AwardDialog
        prefix={prefix}
        members={list}
        open={dialog?.kind === 'award'}
        member={dialog?.kind === 'award' ? dialog.member : undefined}
        onClose={closeDialog}
      />
      <UploadDialog prefix={prefix} open={dialog?.kind === 'upload'} onClose={closeDialog} />
      <DiscordSyncDialog prefix={prefix} open={dialog?.kind === 'discord'} onClose={closeDialog} />
      <MemberDrawer
        prefix={prefix}
        member={viewed}
        onClose={() => setViewed(null)}
        onEdit={(member) => setDialog({ kind: 'member', member })}
        onAward={(member) => setDialog({ kind: 'award', member: memberKey(member) })}
      />
      <MemberDialog
        prefix={prefix}
        open={dialog?.kind === 'member'}
        member={dialog?.kind === 'member' ? dialog.member : null}
        onClose={closeDialog}
      />
    </>
  );
}

// useState would do the same, but the url gives us more for free: reload keeps the drawer open, and you can send
// the link to somebody.
// The open member is in the URL (?member=<email or uuid>), so a link opens the drawer.
function useViewedMember(members: PointsMember[]): [PointsMember | null, (member: PointsMember | null) => void] {
  const [params, setParams] = useSearchParams();
  const key = params.get('member');
  const viewed = key ? members.find((member) => memberKey(member) === key || member.uuid === key) : undefined;
  const setViewed = (member: PointsMember | null) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (member) next.set('member', memberKey(member));
        else next.delete('member');
        return next;
      },
      { replace: true },
    );
  return [viewed ?? null, setViewed];
}

function PointsActions({ onOpen }: { onOpen: (dialog: OpenDialog) => void }) {
  return (
    <>
      <Button onClick={() => onOpen({ kind: 'discord' })} aria-label="Add from Discord">
        <RefreshCw className="size-4" /> <span className="hidden sm:inline">Add from Discord</span>
      </Button>
      <Button onClick={() => onOpen({ kind: 'member', member: null })} aria-label="Add member">
        <UserPlus className="size-4" /> <span className="hidden sm:inline">Add member</span>
      </Button>
      <Button onClick={() => onOpen({ kind: 'upload' })} aria-label="Upload CSV">
        <Upload className="size-4" /> <span className="hidden sm:inline">Upload CSV</span>
      </Button>
      <Button variant="primary" onClick={() => onOpen({ kind: 'award', member: '' })}>
        <Plus className="size-4" /> Award points
      </Button>
    </>
  );
}

// The newest CSV import, while it runs and until the officer closes the note.
function RunningImport({ prefix }: { prefix: string }) {
  const newest = usePointsImports(prefix).data?.imports[0];
  const [hiddenId, setHiddenId] = useState<number | null>(null);
  if (!newest || !isImportRunning(newest) || newest.id === hiddenId) return null;
  return (
    <Notice onDismiss={() => setHiddenId(newest.id)}>
      <div className="mb-2">CSV import for {newest.event} is running.</div>
      <ImportProgress done={newest.rows_done} total={newest.rows_total} />
    </Notice>
  );
}

function PointsStats({ members, entries, eventCount }: { members?: MembersBody; entries?: PointEntry[]; eventCount: number }) {
  const total = (members?.users ?? []).reduce((sum, member) => sum + member.points, 0);
  const given = givenIn30Days(entries ?? []);
  return (
    <StatGrid className="mb-6">
      <Stat label="Members" value={members ? compact(members.total_users) : '-'} icon={<Users className="size-4" />} />
      <Stat label="Total points" value={members ? compact(total) : '-'} icon={<Coins className="size-4" />} />
      <Stat label="Given in 30 days" value={entries ? compact(given.total) : '-'} sub={entries ? entryCount(given.count) : undefined} />
      <Stat label="Events" value={entries ? eventCount : '-'} icon={<CalendarCheck className="size-4" />} />
    </StatGrid>
  );
}
