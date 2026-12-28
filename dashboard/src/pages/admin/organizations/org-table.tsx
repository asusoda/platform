// The table of orgs, with the actions of each row.
import { ArrowRight, Building2, Trash2, UserCog } from 'lucide-react';
import { Link } from 'react-router';
import { OrgMark } from '../../../components/org-mark';
import { Badge, Button, EmptyState, Mono, Table, Td, Th, Tr } from '../../../components/ui';
import type { SuperadminOrg } from '../../../lib/types';

const openLink =
  'inline-flex size-8 shrink-0 items-center justify-center rounded-md text-muted transition-colors duration-150 hover:bg-panel-2 hover:text-fg';

type Actions = { onRole: (org: SuperadminOrg) => void; onRemove: (org: SuperadminOrg) => void };

export function OrgTable({ orgs, onRole, onRemove }: { orgs: SuperadminOrg[] } & Actions) {
  if (!orgs.length) return <EmptyState icon={Building2} title="No organizations" />;
  return (
    <Table>
      <thead>
        <tr>
          <Th>Organization</Th>
          <Th className="hidden text-right sm:table-cell">Members</Th>
          <Th className="hidden text-right lg:table-cell">Modules</Th>
          <Th className="hidden md:table-cell">Officer role</Th>
          <Th className="hidden md:table-cell">Status</Th>
          <Th>
            <span className="sr-only">Actions</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {orgs.map((org) => (
          <Tr key={org.id}>
            <Td className="w-full max-w-0 py-2.5">
              <OrgName org={org} />
            </Td>
            <Td className="hidden text-right text-muted tabular-nums sm:table-cell">{org.members}</Td>
            <Td className="hidden text-right text-muted tabular-nums lg:table-cell">{org.modules_on.length}</Td>
            <Td className="hidden whitespace-nowrap md:table-cell">
              {org.officer_role_id ? <Mono>{org.officer_role_id}</Mono> : <Badge tone="warn">Not set</Badge>}
            </Td>
            <Td className="hidden md:table-cell">
              <Badge tone={org.is_active ? 'ok' : 'muted'}>{org.is_active ? 'Active' : 'Inactive'}</Badge>
            </Td>
            <Td>
              <OrgActions org={org} onRole={onRole} onRemove={onRemove} />
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

function OrgName({ org }: { org: SuperadminOrg }) {
  return (
    <div className="flex items-center gap-3">
      <OrgMark name={org.name} logoUrl={org.icon_url} className="size-7" />
      <div className="min-w-0">
        <span className="block truncate font-medium">{org.name}</span>
        <span className="flex items-center gap-2">
          <Mono className="truncate">{org.prefix}</Mono>
          {org.is_active ? null : <Badge className="md:hidden">Inactive</Badge>}
          {org.near.length ? <Badge tone="warn">Near {org.near.length === 1 ? 'a limit' : `${org.near.length} limits`}</Badge> : null}
        </span>
      </div>
    </div>
  );
}

function OrgActions({ org, onRole, onRemove }: { org: SuperadminOrg } & Actions) {
  return (
    <div className="flex justify-end gap-1">
      <Button variant="ghost" size="icon" onClick={() => onRole(org)} aria-label={`Set officer role for ${org.name}`} title="Officer role">
        <UserCog className="size-4" />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        className="hover:text-bad"
        onClick={() => onRemove(org)}
        aria-label={`Remove ${org.name}`}
        title="Remove"
      >
        <Trash2 className="size-4" />
      </Button>
      {org.is_active ? (
        <Link to={`/${org.prefix}`} className={openLink} aria-label={`Open ${org.name}`} title="Open">
          <ArrowRight className="size-4" />
        </Link>
      ) : (
        <span className="size-8" aria-hidden />
      )}
    </div>
  );
}
