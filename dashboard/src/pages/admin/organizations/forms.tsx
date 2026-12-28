// The forms of the organization dialogs: set the officer role, remove an org, add an org.
import { type FormEvent, useState } from 'react';
import { Button, Code, ErrorNote, Field, FormActions, Input, Mono, Select } from '../../../components/ui';
import type { AvailableGuild, SuperadminOrg } from '../../../lib/types';
import { explainError, useAddOrg, useGuildRoles, useRemoveOrg, useSaveOfficerRole } from '../use-orgs';

export function OfficerRoleForm({ org, onClose }: { org: SuperadminOrg; onClose: () => void }) {
  const saved = org.officer_role_id ?? '';
  const [roleId, setRoleId] = useState(saved);
  const { data, error, isLoading } = useGuildRoles(org.guild_id);
  const save = useSaveOfficerRole(org, onClose);
  const roles = data?.roles ?? [];
  // The saved role was deleted on Discord. It stays in the select, so the officer sees what is set.
  const isUnknown = roleId && data && !roles.some((role) => role.id === roleId);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(roleId);
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      {error ? <ErrorNote error={explainError(error)} /> : null}
      <Field label="Officer role" hint="Members with this role can use the dashboard for this organization.">
        <Select value={roleId} onChange={(event) => setRoleId(event.target.value)} disabled={!data}>
          <option value="">{isLoading ? 'Loading roles...' : 'No officer role'}</option>
          {isUnknown ? <option value={roleId}>Unknown role {roleId}</option> : null}
          {roles.map((role) => (
            <option key={role.id} value={role.id}>
              {role.name}
            </option>
          ))}
        </Select>
      </Field>
      {roleId ? (
        <p className="text-xs text-muted">
          Role ID <Code>{roleId}</Code>
        </p>
      ) : (
        <p className="text-xs text-muted">With no officer role, no member can open this org in the dashboard.</p>
      )}
      <FormActions error={explainError(save.error)}>
        <Button variant="primary" disabled={!data || roleId === saved || save.isPending}>
          Save role
        </Button>
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

export function RemoveOrgForm({ org, onClose }: { org: SuperadminOrg; onClose: () => void }) {
  const [typed, setTyped] = useState('');
  const remove = useRemoveOrg(org, onClose);
  const isConfirmed = typed === org.prefix;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (isConfirmed) remove.mutate();
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <div className="rounded-lg border border-bad/30 bg-bad/10 p-3 text-sm text-pretty text-bad">
        This deletes <strong className="font-semibold">{org.name}</strong> and all of its data: members, points, orders and settings. You cannot undo it.
      </div>
      <Field label={`Type ${org.prefix} to confirm`}>
        <Input
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          autoComplete="off"
          spellCheck={false}
          className="font-mono"
          placeholder={org.prefix}
        />
      </Field>
      <FormActions error={remove.error}>
        <Button variant="danger" disabled={!isConfirmed || remove.isPending}>
          Remove organization
        </Button>
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

export function AddOrgForm({ guild, onClose }: { guild: AvailableGuild; onClose: () => void }) {
  const add = useAddOrg(guild, onClose);
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-2 text-sm">
        <dt className="text-muted">Server</dt>
        <dd className="truncate font-medium">{guild.name}</dd>
        <dt className="text-muted">Server ID</dt>
        <dd>
          <Mono>{guild.id}</Mono>
        </dd>
        <dt className="text-muted">Prefix</dt>
        <dd>
          <Code>{buildPrefix(guild.name, guild.id)}</Code>
        </dd>
      </dl>
      <p className="text-xs text-muted">Set the officer role next.</p>
      <FormActions error={explainError(add.error)}>
        <Button variant="primary" onClick={() => add.mutate()} disabled={add.isPending}>
          Add organization
        </Button>
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </FormActions>
    </div>
  );
}

// The dashboard paths that cannot be a prefix, as RESERVED_PREFIXES in modules/organizations/service.py.
const RESERVED = new Set(['admin', 'auth', 'login', 'store', 'godfather']);
const MAX_PREFIX = 20;
const MIN_PREFIX = 2;
// Added to a reserved name, which makes it free.
const ORG_SUFFIX = '_org';

// The prefix the server gives a new organization, from prefix_for in modules/superadmin/service.py.
function buildPrefix(name: string, guildId: string): string {
  const words = name.toLowerCase().replace(/[^a-z0-9]+/g, '_');
  const prefix = trimUnderscores(trimUnderscores(words).slice(0, MAX_PREFIX));
  if (prefix.length < MIN_PREFIX) return `org_${guildId.slice(-6)}`;
  return RESERVED.has(prefix) ? prefix.slice(0, MAX_PREFIX - ORG_SUFFIX.length) + ORG_SUFFIX : prefix;
}

const trimUnderscores = (text: string) => text.replace(/^_+|_+$/g, '');
