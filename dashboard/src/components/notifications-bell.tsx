// The bell in the top bar: the count of open notifications and a panel with the newest ones.
import { Popover } from '@base-ui/react/popover';
import { Bell, CheckCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router';
import { useCurrentOrg } from '../lib/org';
import { useNotificationChange, useNotifications } from '../lib/queries';
import type { Notification } from '../lib/types';
import { NotificationItem } from './notification-item';
import { Tooltip } from './tooltip';
import { Button, cx } from './ui';

// How many notifications the panel shows.
const PREVIEW_ROWS = 6;
// The highest count that fits on the bell.
const MAX_COUNT = 99;

export function NotificationsBell() {
  const { prefix } = useCurrentOrg();
  const { data } = useNotifications(prefix);
  const [isOpen, setIsOpen] = useState(false);
  const { pathname } = useLocation();
  const open = (data?.notifications ?? []).filter((item) => !item.resolved_at);
  const count = data?.open ?? 0;
  const close = () => setIsOpen(false);

  // The panel closes when the officer goes to another page.
  useEffect(close, [pathname]);

  return (
    <Popover.Root open={isOpen} onOpenChange={setIsOpen}>
      <Tooltip label="Notifications" side="bottom" disabled={isOpen}>
        <Popover.Trigger
          aria-label={count ? `Notifications, ${count} open` : 'Notifications'}
          className={cx(
            'relative flex size-8 cursor-pointer items-center justify-center rounded-md text-muted transition-colors duration-150 hover:bg-panel-2 hover:text-fg',
            isOpen && 'bg-panel-2 text-fg',
          )}
        >
          <Bell className="size-4" />
          {count ? (
            <span className="absolute top-1 right-1 flex h-3.5 min-w-3.5 animate-in items-center justify-center rounded-full bg-bad px-1 text-[10px] leading-none font-semibold text-white tabular-nums ring-2 ring-bg">
              {count > MAX_COUNT ? `${MAX_COUNT}+` : count}
            </span>
          ) : null}
        </Popover.Trigger>
      </Tooltip>
      <Popover.Portal>
        <Popover.Positioner side="bottom" align="end" sideOffset={8} className="z-50 outline-none">
          <Popover.Popup
            aria-label="Notifications"
            initialFocus={false}
            className="w-[min(400px,calc(100vw-24px))] origin-(--transform-origin) overflow-hidden rounded-xl border border-line bg-panel text-fg shadow-xl outline-none transition duration-150 data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0"
          >
            <Panel prefix={prefix} open={open} onClose={close} />
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}

// open holds the notifications that nobody resolved yet.
function Panel({ prefix, open, onClose }: { prefix: string; open: Notification[]; onClose: () => void }) {
  const change = useNotificationChange(prefix);
  const resolveAll = () => change.mutate({ action: 'resolve', ids: open.map((item) => item.id) });
  return (
    <>
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-2.5">
        <span className="text-sm font-medium">Notifications</span>
        {open.length ? (
          <Button variant="ghost" className="h-7 px-2 text-xs" disabled={change.isPending} onClick={resolveAll}>
            <CheckCheck className="size-3.5" /> Resolve all
          </Button>
        ) : null}
      </div>
      {open.length ? (
        <ul className="max-h-[60vh] divide-y divide-line overflow-y-auto overscroll-contain">
          {open.slice(0, PREVIEW_ROWS).map((item) => (
            <NotificationItem key={item.id} item={item} compact onOpen={onClose} />
          ))}
        </ul>
      ) : (
        <div className="flex flex-col items-center gap-1.5 px-4 py-8 text-center">
          <CheckCheck className="size-5 text-muted" />
          <span className="text-sm">Nothing needs attention</span>
        </div>
      )}
      <Link
        to={`/${prefix}/activity`}
        className="block border-t border-line px-4 py-2.5 text-center text-xs text-muted transition-colors hover:bg-panel-2/60 hover:text-fg"
      >
        {open.length > PREVIEW_ROWS ? `View all ${open.length}` : 'View all notifications'}
      </Link>
    </>
  );
}
