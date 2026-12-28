// One notification: the module, the subject, the message, a link to the page that fixes it, and resolve or reopen.
import { ArrowUpRight, Check, RotateCcw } from 'lucide-react';
import { Link } from 'react-router';
import { timeAgo } from '../lib/format';
import { moduleLabel } from '../lib/modules';
import { useCurrentOrg } from '../lib/org';
import { useNotificationChange } from '../lib/queries';
import type { Notification } from '../lib/types';
import { Tooltip } from './tooltip';
import { Badge, Checkbox, cx, Mono, Spinner } from './ui';

const DOT_CLASS = { muted: 'bg-muted/50', bad: 'bg-bad', active: 'bg-info' } as const;

type NotificationItemProps = {
  item: Notification;
  // The short form in the panel of the bell.
  compact?: boolean;
  // Runs when the officer follows the link.
  onOpen?: () => void;
  isSelected?: boolean;
  // With onSelect, a checkbox takes the place of the dot.
  onSelect?: () => void;
};

export function NotificationItem({ item, compact = false, onOpen, isSelected = false, onSelect }: NotificationItemProps) {
  const isResolved = Boolean(item.resolved_at);
  const tone = itemTone(item);
  return (
    <li
      className={cx(
        'group flex items-start gap-3 px-4 py-3 transition-colors hover:bg-panel-2/40',
        isResolved && 'opacity-70',
        isSelected && 'bg-panel-2/60',
      )}
    >
      {onSelect ? (
        <Checkbox checked={isSelected} onChange={onSelect} label={`Select ${item.subject}`} reveal className="mt-0.5" />
      ) : (
        <span className={cx('mt-1.5 size-1.5 shrink-0 rounded-full', DOT_CLASS[tone])} aria-hidden />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 items-center gap-2">
          <Badge tone={tone}>{moduleLabel(item.module)}</Badge>
          <Mono className="truncate text-xs text-fg" title={item.subject}>
            {item.subject}
          </Mono>
          {item.at ? <span className="ml-auto shrink-0 text-xs text-muted tabular-nums">{timeAgo(item.at)}</span> : null}
        </div>
        <p className={cx('mt-1 text-sm break-words text-muted', compact && 'line-clamp-2')} title={item.message}>
          {item.message}
        </p>
        {item.resolved_at && !compact ? <p className="mt-1 text-xs text-muted">Resolved {timeAgo(item.resolved_at)}</p> : null}
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {item.link ? <OpenLink module={item.module} link={item.link} onOpen={onOpen} /> : null}
        <ResolveButton id={item.id} isResolved={isResolved} />
      </div>
    </li>
  );
}

function OpenLink({ module, link, onOpen }: { module: string; link: string; onOpen?: () => void }) {
  const { prefix } = useCurrentOrg();
  const label = `Open ${moduleLabel(module)}`;
  return (
    <Tooltip label={label} side="top">
      <Link
        to={`/${prefix}/${link}`}
        onClick={onOpen}
        aria-label={label}
        className="flex size-7 items-center justify-center rounded-md text-muted transition-colors hover:bg-panel-2 hover:text-fg"
      >
        <ArrowUpRight className="size-4" />
      </Link>
    </Tooltip>
  );
}

function ResolveButton({ id, isResolved }: { id: string; isResolved: boolean }) {
  const { prefix } = useCurrentOrg();
  const change = useNotificationChange(prefix);
  const label = isResolved ? 'Reopen' : 'Resolve';
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        disabled={change.isPending}
        aria-label={label}
        onClick={() => change.mutate({ action: isResolved ? 'reopen' : 'resolve', ids: [id] })}
        className="flex size-7 cursor-pointer items-center justify-center rounded-md text-muted transition-colors hover:bg-panel-2 hover:text-fg disabled:opacity-50"
      >
        <ActionIcon isBusy={change.isPending} isResolved={isResolved} />
      </button>
    </Tooltip>
  );
}

function ActionIcon({ isBusy, isResolved }: { isBusy: boolean; isResolved: boolean }) {
  if (isBusy) return <Spinner className="size-3.5" />;
  return isResolved ? <RotateCcw className="size-3.5" /> : <Check className="size-4" />;
}

function itemTone(item: Notification): keyof typeof DOT_CLASS {
  if (item.resolved_at) return 'muted';
  return item.level === 'info' ? 'active' : 'bad';
}
