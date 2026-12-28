// The frame of a space: the sidebar (or the drawer on a phone), the top bar with the crumbs, and the page.
// header and nav fill the sidebar; the footer with sign out and the theme is the same in every space. page is the
// registry entry of the current page, which PageHeader reads.
import { Menu, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react';
import { type ReactNode, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router';
import { useSidebarCollapsed } from '../../lib/sidebar';
import { MOD_KEY, Tooltip } from '../tooltip';
import { cx, type PageMeta, PageMetaProvider } from '../ui';
import { SidebarFooter, type SidebarState } from './sidebar';

const iconButton =
  'flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-md text-muted transition-colors duration-150 hover:bg-panel-2 hover:text-fg';

export function Frame({
  header,
  nav,
  crumbs,
  actions,
  page,
}: {
  header: (state: SidebarState) => ReactNode;
  nav: (state: SidebarState) => ReactNode;
  crumbs: ReactNode;
  actions?: ReactNode;
  page?: PageMeta;
}) {
  const [drawerOpen, setDrawerOpen] = useDrawer();
  const [collapsed, toggle] = useSidebarCollapsed();
  const closeDrawer = () => setDrawerOpen(false);

  const sidebar = (state: SidebarState, className: string) => (
    <div className={cx('flex h-full flex-col', className)}>
      <div className="p-2">{header(state)}</div>
      <div className="flex min-h-0 flex-1 flex-col overflow-x-hidden overflow-y-auto px-2 pb-2 [scrollbar-width:thin]">{nav(state)}</div>
      <SidebarFooter collapsed={state.collapsed} />
    </div>
  );

  return (
    <div className="shell min-h-screen" data-collapsed={collapsed || undefined}>
      <aside aria-label="Sidebar" className="sticky top-0 hidden h-screen overflow-hidden border-r border-line md:block">
        {sidebar({ collapsed }, 'w-[248px]')}
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-20 flex h-12 items-center gap-2 border-b border-line bg-bg/85 px-3 backdrop-blur-md sm:px-4">
          <button type="button" aria-label="Open menu" className={cx(iconButton, 'md:hidden')} onClick={() => setDrawerOpen(true)}>
            <Menu className="size-[18px]" />
          </button>
          <CollapseButton collapsed={collapsed} onToggle={toggle} />
          <span aria-hidden className="mx-1 h-4 w-px bg-line-strong" />
          <nav aria-label="Breadcrumb" className="min-w-0 flex-1">
            <ol className="flex min-w-0 items-center gap-1.5 text-sm">{crumbs}</ol>
          </nav>
          {actions}
        </header>
        <main className="mx-auto w-full max-w-6xl min-w-0 px-4 pt-8 pb-16 sm:px-6 lg:px-10">
          <PageMetaProvider value={page}>
            <Outlet />
          </PageMetaProvider>
        </main>
      </div>
      <Drawer open={drawerOpen} onClose={closeDrawer}>
        {sidebar({ collapsed: false, onNavigate: closeDrawer }, 'w-full')}
      </Drawer>
    </div>
  );
}

// Whether the drawer of a phone is open. A new page and Escape close it.
function useDrawer(): [boolean, (open: boolean) => void] {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open]);
  return [open, setOpen];
}

function CollapseButton({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const label = collapsed ? 'Expand sidebar' : 'Collapse sidebar';
  return (
    <span className="hidden md:contents">
      <Tooltip label={label} keys={[MOD_KEY, 'B']} side="bottom">
        <button
          type="button"
          aria-label={label}
          aria-keyshortcuts="Control+B Meta+B ["
          aria-expanded={!collapsed}
          className={iconButton}
          onClick={onToggle}
        >
          {collapsed ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
        </button>
      </Tooltip>
    </span>
  );
}

// The sidebar on a phone: a panel that slides in from the left. It stays in the page while closed, but inert.
function Drawer({ open, onClose, children }: { open: boolean; onClose: () => void; children: ReactNode }) {
  return (
    <div className={cx('fixed inset-0 z-30 md:hidden', !open && 'pointer-events-none')} inert={!open}>
      <div
        className={cx('absolute inset-0 bg-black/40 backdrop-blur-[2px] transition-opacity duration-200', open ? 'opacity-100' : 'opacity-0')}
        onClick={onClose}
      />
      <aside
        aria-label="Menu"
        className={cx(
          'absolute inset-y-0 left-0 w-[264px] max-w-[85vw] overflow-hidden border-r border-line bg-bg shadow-xl transition-transform duration-200 ease-out',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <button
          aria-label="Close menu"
          className="absolute top-2.5 right-2 z-10 flex size-8 cursor-pointer items-center justify-center rounded-md text-muted hover:bg-panel-2 hover:text-fg"
          onClick={onClose}
        >
          <X className="size-4" />
        </button>
        <div className="h-full pt-11">{children}</div>
      </aside>
    </div>
  );
}
