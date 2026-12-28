// The members of the server that match the filter. A click adds or removes one.
import { Check, Plus } from 'lucide-react';
import type { ReactNode } from 'react';
import { Button, cx } from '../../../components/ui';
import type { ServerMember } from './use-members';

// The element ids that tie the search field to the list, for screen readers.
export const listId = (id: string) => `${id}-hits`;
export const optionId = (id: string, member: ServerMember) => `${id}-hit-${member.id}`;

export function MemberList({
  id,
  members,
  users,
  active,
  onActive,
  onToggle,
  footer,
}: {
  id: string;
  members: ServerMember[];
  users: string[];
  active: number;
  onActive: (index: number) => void;
  onToggle: (member: ServerMember) => void;
  footer: ReactNode;
}) {
  return (
    <div className="rounded-lg border border-line bg-panel">
      {members.length ? (
        <ul id={listId(id)} role="listbox" aria-label="Server members" aria-multiselectable className="max-h-64 overflow-y-auto p-1">
          {members.map((member, index) => (
            <li
              key={member.id}
              id={optionId(id, member)}
              role="option"
              aria-selected={users.includes(member.id)}
              onMouseEnter={() => onActive(index)}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => onToggle(member)}
              className={cx('flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm', index === active && 'bg-panel-2')}
            >
              <MemberOption member={member} isAdded={users.includes(member.id)} />
            </li>
          ))}
        </ul>
      ) : null}
      {footer}
    </div>
  );
}

function MemberOption({ member, isAdded }: { member: ServerMember; isAdded: boolean }) {
  return (
    <>
      <MemberAvatar member={member} />
      <span className="truncate">{member.name}</span>
      {member.username && member.username !== member.name ? <span className="truncate text-xs text-muted">@{member.username}</span> : null}
      {isAdded ? (
        <span className="ml-auto inline-flex items-center gap-1 text-xs text-ok">
          <Check className="size-3.5" /> Added
        </span>
      ) : (
        <span className="ml-auto text-xs text-muted">Add</span>
      )}
    </>
  );
}

function MemberAvatar({ member }: { member: ServerMember }) {
  if (member.avatar) return <img src={member.avatar} alt="" className="size-6 shrink-0 rounded-full" />;
  return (
    <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-panel-2 text-[11px] font-medium text-muted uppercase">
      {member.name.slice(0, 1)}
    </span>
  );
}

// The line under the list: how many members match, and a button that adds all of them.
export function ListFooter({
  status,
  isError,
  hasMembers,
  addAll,
}: {
  status: string;
  isError: boolean;
  hasMembers: boolean;
  addAll: { label: string; isPending: boolean; onClick: () => void } | null;
}) {
  return (
    <div
      className={cx(
        'flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs',
        hasMembers && 'border-t border-line',
        isError ? 'text-bad' : 'text-muted',
      )}
    >
      <span>{status}</span>
      {addAll ? (
        <Button type="button" variant="ghost" onClick={addAll.onClick} disabled={addAll.isPending}>
          <Plus className="size-3.5" />
          {addAll.isPending ? 'Adding...' : addAll.label}
        </Button>
      ) : null}
    </div>
  );
}
