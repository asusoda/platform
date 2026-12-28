// Every org, from the database, and the Discord servers with no org, from the bot.
import { Unplug } from 'lucide-react';
import { useState } from 'react';
import { Button, Card, CardHeader, Dialog, EmptyState, ListBody, PageHeader } from '../../../components/ui';
import { isBotDown } from '../../../lib/queries';
import type { AvailableGuild, SuperadminOrg } from '../../../lib/types';
import { useAdminOrgs, useAvailableGuilds } from '../use-orgs';
import { AddOrgForm, OfficerRoleForm, RemoveOrgForm } from './forms';
import { GuildTable } from './guild-table';
import { OrgTable } from './org-table';

// The dialog that is open, and what it is about.
type Opened = { kind: 'role' | 'remove'; org: SuperadminOrg } | { kind: 'add'; guild: AvailableGuild } | null;

export function OrganizationsPage() {
  const [opened, setOpened] = useState<Opened>(null);
  return (
    <>
      <PageHeader />
      <div className="space-y-6">
        <OrgsCard onRole={(org) => setOpened({ kind: 'role', org })} onRemove={(org) => setOpened({ kind: 'remove', org })} />
        <GuildsCard onAdd={(guild) => setOpened({ kind: 'add', guild })} />
      </div>
      <OrgDialogs opened={opened} onClose={() => setOpened(null)} />
    </>
  );
}

function OrgsCard({ onRole, onRemove }: { onRole: (org: SuperadminOrg) => void; onRemove: (org: SuperadminOrg) => void }) {
  const { data: orgs, error, isLoading } = useAdminOrgs();
  const title = orgs ? `${orgs.length} ${orgs.length === 1 ? 'organization' : 'organizations'}` : 'Organizations';
  return (
    <Card>
      <CardHeader title={title} />
      <ListBody error={error} loading={isLoading}>
        <OrgTable orgs={orgs ?? []} onRole={onRole} onRemove={onRemove} />
      </ListBody>
    </Card>
  );
}

function GuildsCard({ onAdd }: { onAdd: (guild: AvailableGuild) => void }) {
  const guilds = useAvailableGuilds();
  const isDown = isBotDown(guilds.error);
  return (
    <Card>
      <CardHeader title="Discord servers without an org" />
      {isDown ? (
        <EmptyState
          icon={Unplug}
          title="Discord bot not available"
          action={
            <Button onClick={() => guilds.refetch()} disabled={guilds.isFetching}>
              Try again
            </Button>
          }
        />
      ) : (
        <ListBody error={guilds.error} loading={guilds.isLoading} rows={2}>
          <GuildTable guilds={guilds.data?.available_guilds ?? []} onAdd={onAdd} />
        </ListBody>
      )}
    </Card>
  );
}

function OrgDialogs({ opened, onClose }: { opened: Opened; onClose: () => void }) {
  const role = opened?.kind === 'role' ? opened.org : null;
  const remove = opened?.kind === 'remove' ? opened.org : null;
  const add = opened?.kind === 'add' ? opened.guild : null;
  return (
    <>
      <Dialog open={role !== null} onClose={onClose} title="Officer role" description={role?.name}>
        {role ? <OfficerRoleForm org={role} onClose={onClose} /> : null}
      </Dialog>
      <Dialog open={remove !== null} onClose={onClose} title="Remove org" description={remove?.name}>
        {remove ? <RemoveOrgForm org={remove} onClose={onClose} /> : null}
      </Dialog>
      <Dialog open={add !== null} onClose={onClose} title="Add org" description="Make an org for this Discord server.">
        {add ? <AddOrgForm guild={add} onClose={onClose} /> : null}
      </Dialog>
    </>
  );
}
