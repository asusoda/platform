// The menu behind the three dots of a table row.
import { MoreHorizontal } from 'lucide-react';
import { type ComponentType, type ReactNode, useId, useRef } from 'react';
import { Button, cx } from '../../components/ui';

// Pixels between the menu and its button, and between the menu and the edge of the screen.
const GAP = 4;
const SCREEN_EDGE = 8;

// the menu lives inside a table that scrolls, and a scrolling box cuts off everything that sticks out. a popover is
// drawn above the whole page, so nothing can cut it. the price: we have to calculate the position ourselves.
// A dropdown of row actions on the popover API, so table and card overflow do not clip it.
export function RowMenu({ label, children }: { label: string; children: (close: () => void) => ReactNode }) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const close = () => menu.current?.hidePopover();
  return (
    <>
      <Button ref={button} variant="ghost" size="icon" aria-label={label} title="More" popoverTarget={id}>
        <MoreHorizontal className="size-4" />
      </Button>
      <div
        ref={menu}
        id={id}
        popover="auto"
        onToggle={(event) => {
          if (event.newState !== 'open' || !button.current || !menu.current) return;
          placeMenu(menu.current, button.current);
          window.addEventListener('scroll', close, { once: true, capture: true });
          menu.current.querySelector('button')?.focus();
        }}
        className="m-0 min-w-44 rounded-lg border border-line bg-panel p-1 text-fg shadow-lg"
      >
        {children(close)}
      </div>
    </>
  );
}

// Below the button when there is room, above it when there is not, with the right edges in line.
function placeMenu(menu: HTMLElement, button: HTMLElement) {
  const box = button.getBoundingClientRect();
  const fitsBelow = window.innerHeight - box.bottom > menu.offsetHeight + SCREEN_EDGE;
  menu.style.top = fitsBelow ? `${box.bottom + GAP}px` : `${box.top - menu.offsetHeight - GAP}px`;
  menu.style.left = `${Math.max(SCREEN_EDGE, box.right - menu.offsetWidth)}px`;
}

export function MenuItem({
  icon: Icon,
  danger,
  className,
  children,
  onClick,
  disabled,
}: {
  icon: ComponentType<{ className?: string }>;
  danger?: boolean;
  className?: string;
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={cx(
        'flex h-8 w-full cursor-pointer items-center gap-2 rounded-md px-2 text-left text-sm transition-colors outline-none focus-visible:bg-panel-2 disabled:pointer-events-none disabled:opacity-50',
        danger ? 'text-bad hover:bg-bad/10 focus-visible:bg-bad/10' : 'hover:bg-panel-2',
        className,
      )}
    >
      <Icon className="size-4 shrink-0 opacity-80" />
      {children}
    </button>
  );
}

export function MenuSeparator() {
  return <div role="separator" className="my-1 h-px bg-line" />;
}
