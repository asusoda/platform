// The shell of an org: its pages from pages/registry.tsx, as Org / Section / Page.
import { useQueryClient } from '@tanstack/react-query';
import { Globe, ShieldCheck } from 'lucide-react';
import { useEffect } from 'react';
import { Link, useNavigate } from 'react-router';
import { useAccentColor } from '../../lib/branding';
import { useCurrentOrg, useOrganizations } from '../../lib/org';
import { useBranding, useModules, useSuperadmin } from '../../lib/queries';
import { type PageEntry, PAGES, SECTIONS } from '../../pages/registry';
import { NotificationsBell } from '../notifications-bell';
import { OrgMark } from '../org-mark';
import { Tooltip } from '../tooltip';
import { cx } from '../ui';
import { ADMIN_PATH } from './admin-mark';
import { Crumb, HomeCrumb } from './crumbs';
import { useCurrentEntry } from './current-entry';
import { Frame } from './frame';
import { type SidebarState, SidebarNav, Switcher } from './sidebar';
import { itemClass, labelClass, quietItem } from './styles';

export function Shell() {
  const { org, prefix } = useCurrentOrg();
  const branding = useBranding(prefix);
  const page = useCurrentEntry(PAGES);
  const client = useQueryClient();
  useAccentColor(branding.data?.accent_color);
  const name = org?.name ?? prefix;
  const section = SECTIONS.find((section) => section.id === page?.section);
  const sectionTitle = section && 'title' in section ? section.title : undefined;

  // The page requests start with the org list, not after the module check of a gated page.
  useEffect(() => {
    if (page?.prefetch && prefix) page.prefetch(client, prefix);
  }, [client, page, prefix]);

  useEffect(() => {
    document.title = page ? `${page.label} - ${name} - Platform` : 'Platform';
  }, [page, name]);

  return (
    <Frame
      page={page}
      header={(state) => <OrgSwitcher {...state} />}
      nav={(state) => <OrgNav {...state} />}
      crumbs={
        <>
          <HomeCrumb to={`/${prefix}`} mark={<OrgMark name={name} logoUrl={branding.data?.logo_url} className="size-5" />} name={name} />
          {sectionTitle ? <Crumb className="hidden sm:flex">{sectionTitle}</Crumb> : null}
          {page ? <Crumb current>{page.label}</Crumb> : null}
        </>
      }
      actions={
        <>
          <AdminLink />
          <NotificationsBell />
        </>
      }
    />
  );
}

function OrgSwitcher({ collapsed }: SidebarState) {
  const { org, prefix } = useCurrentOrg();
  const { data } = useOrganizations();
  const { data: superadmin } = useSuperadmin();
  const branding = useBranding(prefix);
  const navigate = useNavigate();
  const name = org?.name ?? prefix;
  const options = (data ?? []).map((org) => ({ value: org.prefix, label: org.name }));
  if (superadmin) options.push({ value: ADMIN_PATH, label: 'Superadmin' });
  return (
    <Switcher
      collapsed={collapsed}
      name={name}
      sub={prefix}
      mark={<OrgMark name={name} logoUrl={branding.data?.logo_url} className="size-7" />}
      value={prefix}
      options={options}
      onPick={(value) => navigate(value === ADMIN_PATH ? ADMIN_PATH : `/${value}`)}
    />
  );
}

function OrgNav({ collapsed, onNavigate }: SidebarState) {
  const { org, prefix } = useCurrentOrg();
  const client = useQueryClient();
  const modules = useModules(org?.id).data?.modules;
  const website = useBranding(prefix).data?.website_url;
  // A module is hidden only when the API says it is off. A page with a list of modules is hidden when all are off.
  const isOff = (name: string) => modules?.some((module) => module.name === name && !module.enabled) ?? false;
  const isShown = (page: PageEntry) => !page.hidden && !(page.module && [page.module].flat().every(isOff));
  const sections = SECTIONS.map((section) => ({
    id: section.id,
    title: 'title' in section ? section.title : undefined,
    items: PAGES.filter((page) => page.section === section.id && isShown(page)).map(({ path, label, icon, prefetch }) => ({
      to: `/${prefix}${path ? `/${path}` : ''}`,
      end: !path,
      label,
      icon,
      onPrefetch: prefetch && prefix ? () => prefetch(client, prefix) : undefined,
    })),
  }));
  return (
    <>
      <SidebarNav sections={sections} collapsed={collapsed} onNavigate={onNavigate} />
      {website ? <WebsiteLink url={website} collapsed={collapsed} /> : null}
    </>
  );
}

function WebsiteLink({ url, collapsed }: { url: string; collapsed: boolean }) {
  const host = new URL(url).host;
  return (
    <div className="mt-3 flex flex-col">
      <Tooltip label={host} disabled={!collapsed}>
        <a
          href={url}
          target="_blank"
          rel="noreferrer"
          aria-label={collapsed ? `Website: ${host}` : undefined}
          className={cx(itemClass, quietItem, collapsed ? 'w-10' : 'w-full')}
        >
          <Globe className="size-4 shrink-0" />
          <span className={labelClass(collapsed)}>{host}</span>
        </a>
      </Tooltip>
    </div>
  );
}

// A link to the superadmin space in the top bar of an org, for the superadmin only.
function AdminLink() {
  const { data: superadmin } = useSuperadmin();
  if (!superadmin) return null;
  return (
    <Tooltip label="Superadmin" side="bottom">
      <Link
        to={ADMIN_PATH}
        aria-label="Superadmin"
        className="flex h-8 shrink-0 items-center gap-1.5 rounded-md px-2 text-xs font-medium text-muted transition-colors hover:bg-panel-2 hover:text-fg"
      >
        <ShieldCheck className="size-4" />
        <span className="hidden sm:inline">Superadmin</span>
      </Link>
    </Tooltip>
  );
}
