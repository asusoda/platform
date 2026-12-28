// An editable list of Discord ids. Officers browse the server's members, filter by role or name, or paste an id.
import { Plus, X } from 'lucide-react';
import { type KeyboardEvent, useEffect, useId, useState } from 'react';
import { Button, cx, IconButton, Input, Select, TextButton } from '../../../components/ui';
import { ApiError } from '../../../lib/api';
import { isDiscordId } from '../shared';
import { ListFooter, listId, MemberList, optionId } from './member-list';
import { MAX_USERS, namesById, type ServerMember, useAllMembers, useMemberNames, useMemberPage, useRoles } from './use-members';

const TYPING_PAUSE_MS = 250;
const ARROW_STEPS: Record<string, number> = { ArrowDown: 1, ArrowUp: -1 };

export function UsersEditor({ prefix, users, onChange }: { prefix: string; users: string[]; onChange: (users: string[]) => void }) {
  const [text, setText] = useState('');
  const [role, setRole] = useState('');
  const [active, setActive] = useState(0);
  const [picked, setPicked] = useState<Record<string, string>>({});
  const id = useId();
  const typed = text.trim();
  const settled = useDebounced(typed, TYPING_PAUSE_MS);
  const search = /^\d+$/.test(settled) ? '' : settled;

  const roles = useRoles(prefix);
  const page = useMemberPage(prefix, search, role);
  const members = page.data?.members ?? [];
  const total = page.data?.total ?? 0;
  const names = useMemberNames(prefix, users.filter((user) => !picked[user]));

  const remember = (added: ServerMember[]) => setPicked((current) => ({ ...current, ...namesById(added) }));
  const remove = (user: string) => onChange(users.filter((other) => other !== user));
  const toggle = (member: ServerMember) => {
    if (users.includes(member.id)) return remove(member.id);
    onChange([...users, member.id]);
    remember([member]);
  };
  const addTypedId = () => {
    if (!users.includes(typed)) onChange([...users, typed]);
    setText('');
  };
  const addAll = useAllMembers(prefix, search, role, (matches) => {
    const added = matches.filter((member) => !users.includes(member.id));
    remember(added);
    onChange([...users, ...added.map((member) => member.id)].slice(0, MAX_USERS));
  });

  const onKeyDown = (event: KeyboardEvent) => {
    const step = ARROW_STEPS[event.key];
    if (step && members.length) {
      event.preventDefault();
      setActive((current) => (current + step + members.length) % members.length);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      if (isDiscordId(typed)) addTypedId();
      else if (members[active]) toggle(members[active]);
    } else if (event.key === 'Escape' && text) {
      event.stopPropagation();
      setText('');
    }
  };

  const roleName = roles.data?.find((option) => option.id === role)?.name ?? 'role';
  const addAllLabel = `Add all ${Math.min(total, MAX_USERS)}${search ? ' shown' : ` in ${roleName}`}`;
  const canAddAll = role && total > 0 && !page.isError;

  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="block text-sm font-medium">
          Allowed members
        </label>
        {users.length ? <TextButton onClick={() => onChange([])}>Clear all ({users.length})</TextButton> : null}
      </div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <RoleSelect
          roles={roles}
          value={role}
          onChange={(next) => {
            setRole(next);
            setActive(0);
          }}
        />
        <div className="flex flex-1 gap-2">
          <Input
            id={id}
            value={text}
            placeholder="Filter by name, or paste a Discord id"
            autoComplete="off"
            role="combobox"
            aria-expanded={members.length > 0}
            aria-controls={listId(id)}
            aria-activedescendant={members[active] ? optionId(id, members[active]) : undefined}
            onChange={(event) => {
              setText(event.target.value);
              setActive(0);
            }}
            onKeyDown={onKeyDown}
          />
          <Button type="button" onClick={addTypedId} disabled={!isDiscordId(typed)} title="Add this Discord id">
            <Plus className="size-4" /> Add id
          </Button>
        </div>
      </div>
      <MemberList
        id={id}
        members={members}
        users={users}
        active={active}
        onActive={setActive}
        onToggle={toggle}
        footer={
          <ListFooter
            status={listStatus({ page, isSettled: typed === settled, search, shown: members.length, total })}
            isError={page.isError}
            hasMembers={members.length > 0}
            addAll={canAddAll ? { label: addAllLabel, isPending: addAll.isPending, onClick: () => addAll.mutate() } : null}
          />
        }
      />
      {addAll.isError ? <p className="text-xs text-bad">{errorText(addAll.error, 'Could not add the role.')}</p> : null}
      <p className="text-xs text-muted">Listed members can always connect.</p>
      <AllowedMembers users={users} names={{ ...names.data, ...picked }} onRemove={remove} />
    </div>
  );
}

function RoleSelect({ roles, value, onChange }: { roles: ReturnType<typeof useRoles>; value: string; onChange: (role: string) => void }) {
  return (
    <Select
      aria-label="Filter by role"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className="sm:w-48"
      disabled={roles.isError}
    >
      <option value="">{roles.isError ? 'Roles unavailable' : 'All roles'}</option>
      {(roles.data ?? []).map((role) => (
        <option key={role.id} value={role.id}>
          {role.name}
        </option>
      ))}
    </Select>
  );
}

function AllowedMembers({ users, names, onRemove }: { users: string[]; names: Record<string, string>; onRemove: (user: string) => void }) {
  if (!users.length) return null;
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Allowed members">
      {users.map((user) => {
        const name = names[user];
        return (
          <li
            key={user}
            title={user}
            className={cx(
              'inline-flex h-7 items-center gap-1 rounded-md border border-line bg-panel-2 pr-0.5 pl-2 text-xs',
              !name && 'font-mono',
            )}
          >
            {name ?? user}
            <IconButton label={`Remove ${name ?? user}`} className="size-6" onClick={() => onRemove(user)}>
              <X className="size-3.5" />
            </IconButton>
          </li>
        );
      })}
    </ul>
  );
}

// What the line under the list says about the members that match.
function listStatus({
  page,
  isSettled,
  search,
  shown,
  total,
}: {
  page: ReturnType<typeof useMemberPage>;
  isSettled: boolean;
  search: string;
  shown: number;
  total: number;
}): string {
  if (page.isError) return errorText(page.error, 'The member list failed. Paste Discord ids.');
  if (page.isPending || (page.isFetching && !shown)) return 'Loading members...';
  if (isSettled && !shown) return search ? 'No member name starts with that.' : 'No members match.';
  if (total > shown) return `Showing ${shown} of ${total}. Type a name to narrow the list.`;
  return `${total} member${total === 1 ? '' : 's'}`;
}

const errorText = (error: unknown, fallback: string) => (error instanceof ApiError ? error.message : fallback);

// if you type "sam" we dont want to search "s", "sa" and "sam". so wait until the typing stops for a moment and
// then ask once.
function useDebounced<T>(value: T, waitMs: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), waitMs);
    return () => window.clearTimeout(timer);
  }, [value, waitMs]);
  return settled;
}
