// The parts of the sidebar: the switcher at the top, the page links in sections, and the footer.
import { ChevronsUpDown, LogOut } from 'lucide-react';
import type { ComponentType, ReactNode } from 'react';
import { NavLink } from 'react-router';
import { useSignOut } from '../../lib/query-client';
import { Tooltip } from '../tooltip';
import { cx } from '../ui';
import { itemClass, labelClass, quietItem } from './styles';
import { ThemeCycle, ThemeSwitch } from './theme-switch';

// What the sidebar parts get: whether the sidebar is a rail, and what to do after a link opens a page.
export type SidebarState = { collapsed: boolean; onNavigate?: () => void };

export type NavLinkItem = { to: string; end?: boolean; label: string; icon: ComponentType<{ className?: string }>; onPrefetch?: () => void };

export type NavSection = { id: string; title?: string; items: NavLinkItem[] };

// The box at the top of the sidebar: the current space and a select that opens another one.
export function Switcher({
  collapsed,
  name,
  sub,
  mark,
  value,
  options,
  onPick,
}: {
  collapsed: boolean;
  name: string;
  sub: string;
  mark: ReactNode;
  value: string;
  options: { value: string; label: string }[];
  onPick: (value: string) => void;
}) {
  return (
    <Tooltip label={name} disabled={!collapsed}>
      <label
        className={cx(
          'relative flex h-10 shrink-0 items-center gap-2.5 overflow-hidden rounded-lg border p-[5px] text-sm transition-[background-color,border-color,box-shadow] duration-150 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring',
          collapsed ? 'w-10 border-transparent hover:bg-panel-2/70' : 'w-full border-line bg-panel shadow-xs hover:bg-panel-2',
        )}
      >
        {mark}
        <span className={cx('min-w-0 flex-1 leading-tight', labelClass(collapsed))}>
          <span className="block truncate font-medium">{name}</span>
          <span className="block truncate font-mono text-[11px] text-muted">{sub}</span>
        </span>
        <ChevronsUpDown className="mr-1 size-4 shrink-0 text-muted" />
        <select
          aria-label="Organization"
          className="absolute inset-0 cursor-pointer opacity-0"
          value={value}
          onChange={(event) => onPick(event.target.value)}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
    </Tooltip>
  );
}

function SectionSlot({ title, collapsed }: { title?: string; collapsed: boolean }) {
  return (
    <div className={cx('relative shrink-0', title ? 'h-8' : 'h-3')}>
      {title ? (
        <h2
          className={cx(
            'absolute bottom-1 left-3 text-[11px] font-medium tracking-wide whitespace-nowrap text-muted/80 uppercase transition-opacity duration-150',
            collapsed && 'opacity-0',
          )}
        >
          {title}
        </h2>
      ) : null}
      <span
        aria-hidden
        className={cx(
          'absolute top-1/2 left-2 h-px w-6 bg-line-strong transition-opacity duration-150',
          collapsed ? 'opacity-100' : 'opacity-0',
        )}
      />
    </div>
  );
}

function NavItem({
  to,
  end,
  label,
  icon: Icon,
  collapsed,
  onNavigate,
  onPrefetch,
}: {
  to: string;
  end?: boolean;
  label: string;
  icon: ComponentType<{ className?: string }>;
  collapsed: boolean;
  onNavigate?: () => void;
  onPrefetch?: () => void;
}) {
  return (
    <Tooltip label={label} disabled={!collapsed}>
      <NavLink
        to={to}
        end={end}
        onClick={onNavigate}
        onMouseEnter={onPrefetch}
        onFocus={onPrefetch}
        aria-label={collapsed ? label : undefined}
        className={({ isActive }) =>
          cx(itemClass, collapsed ? 'w-10' : 'w-full', isActive ? 'bg-panel-2 font-medium text-fg' : quietItem)
        }
      >
        <Icon className="size-4 shrink-0" />
        <span className={labelClass(collapsed)}>{label}</span>
      </NavLink>
    </Tooltip>
  );
}

// The page links of the sidebar, in sections. The first section has no header.
export function SidebarNav({ sections, collapsed, onNavigate }: SidebarState & { sections: NavSection[] }) {
  return (
    <nav aria-label="Pages" className="flex flex-col">
      {sections
        .filter((section) => section.items.length)
        .map((section, index) => (
          <div key={section.id} role="group" aria-label={section.title} className="flex flex-col gap-0.5">
            {index ? <SectionSlot title={section.title} collapsed={collapsed} /> : null}
            {section.items.map((item) => (
              <NavItem key={item.to} {...item} collapsed={collapsed} onNavigate={onNavigate} />
            ))}
          </div>
        ))}
    </nav>
  );
}

export function SidebarFooter({ collapsed }: { collapsed: boolean }) {
  const signOut = useSignOut();
  return (
    <div className="border-t border-line p-2">
      {collapsed ? (
        <div className="flex flex-col gap-0.5">
          <ThemeCycle />
          <Tooltip label="Sign out">
            <button type="button" aria-label="Sign out" onClick={signOut} className={cx(itemClass, quietItem, 'w-10 cursor-pointer')}>
              <LogOut className="size-4 shrink-0" />
            </button>
          </Tooltip>
        </div>
      ) : (
        <div className="flex items-center justify-between gap-2">
          <button type="button" onClick={signOut} className={cx(itemClass, quietItem, 'cursor-pointer')}>
            <LogOut className="size-4 shrink-0" />
            Sign out
          </button>
          <ThemeSwitch />
        </div>
      )}
    </div>
  );
}
