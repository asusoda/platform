// The cards of a module page. A card with nothing to say does not show.
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { LimitTable } from '../../components/limits';
import { NotificationItem } from '../../components/notification-item';
import { Badge, Card, CardError, CardHeader, DocsLink, LinkButton, quietLink, Row } from '../../components/ui';
import { byUse } from '../../lib/limits';
import { moduleDocs, notificationModule } from '../../lib/modules';
import { useLimits, useNotifications } from '../../lib/queries';
import type { CatalogModule, ModuleNeed } from '../../lib/types';
import { useToolGroups } from '../connections/tool-groups';
import { ModuleFeeds, SubmoduleSwitches } from './submodule-rows';

// How many recent notifications of the module the page shows.
const RECENT_ROWS = 5;

// What the module needs: each integration or setting, and whether the org has it.
export function NeedsSection({ module, prefix }: { module: CatalogModule; prefix: string }) {
  if (!module.needs.length) return null;
  return (
    <Section title="Needs">
      {module.needs.map((need) => (
        <Row key={need.key}>
          <span className="min-w-0 flex-1 truncate text-sm">{need.label}</span>
          {need.optional ? <Badge>Optional</Badge> : null}
          <NeedState need={need} module={module} prefix={prefix} />
        </Row>
      ))}
    </Section>
  );
}

function NeedState({ need, module, prefix }: { need: ModuleNeed; module: CatalogModule; prefix: string }) {
  if (need.connected) return <Badge tone="ok">Set</Badge>;
  if (need.kind !== 'integration') return <DocsLink page={moduleDocs(module.name)} className="h-7" />;
  return (
    <LinkButton size="sm" to={`/${prefix}/explore?tab=integrations`}>
      Connect
    </LinkButton>
  );
}

type SubmodulesProps = { module: CatalogModule; prefix: string; isBusy: boolean; onSwitch: (key: string, isOn: boolean) => void };

// The sub-modules of the module with their switches. A shared sub-module's switch is the org's subscription to its
// content. Feeds also lists the presets it offers.
export function SubmodulesSection({ module, prefix, isBusy, onSwitch }: SubmodulesProps) {
  if (!module.submodules.length) return null;
  return (
    <Section title="Sub-modules">
      <div className="-mt-px">
        <SubmoduleSwitches module={module} isBusy={isBusy} onSwitch={onSwitch} />
      </div>
      <div className="-mt-px">
        <ModuleFeeds module={module} prefix={prefix} />
      </div>
    </Section>
  );
}

// The org's use of each limit of the module.
export function LimitsSection({ module, orgId, prefix }: { module: CatalogModule; orgId: number; prefix: string }) {
  const hasLimits = module.limits.length > 0;
  const limits = useLimits(orgId, hasLimits);
  if (!hasLimits) return null;
  const rows = byUse((limits.data?.limits ?? []).filter((limit) => limit.module === module.name));
  return (
    <Section title="Limits" action={<SectionLink to={`/${prefix}/settings#limits`}>All limits</SectionLink>}>
      {limits.error ? <CardError error={limits.error} /> : null}
      {!limits.error && rows.length ? <LimitTable rows={rows} /> : null}
      {!limits.error && !rows.length ? <LimitNames module={module} /> : null}
    </Section>
  );
}

// Only the names, until the numbers load.
function LimitNames({ module }: { module: CatalogModule }) {
  return module.limits.map((limit) => (
    <Row key={limit.key}>
      <span className="text-sm">{limit.label}</span>
    </Row>
  ));
}

// The tool group of the module and whether the org's tokens can call it.
export function ToolsSection({ module, prefix }: { module: CatalogModule; prefix: string }) {
  const { data } = useToolGroups(prefix);
  const group = data?.groups.find((group) => group.layer === 'module' && group.key === module.name);
  if (!data || !group) return null;
  // null allows every group.
  const isAllowed = data.allowed === null || data.allowed.includes(group.key);
  const toolCount = group.tools === null ? 'Tools' : `${group.tools} ${group.tools === 1 ? 'tool' : 'tools'}`;
  return (
    <Section title="Tools">
      <Row>
        <span className="min-w-0 flex-1 text-sm">{toolCount} for agents and tokens</span>
        <Badge tone={isAllowed ? 'ok' : 'muted'}>{isAllowed ? 'Allowed' : 'Not allowed'}</Badge>
        <SectionLink to={`/${prefix}/connections`}>Tool groups</SectionLink>
      </Row>
    </Section>
  );
}

// The newest notifications of the module, with a link to Activity.
export function RecentSection({ module, prefix }: { module: CatalogModule; prefix: string }) {
  const { data } = useNotifications(prefix);
  const recent = (data?.notifications ?? []).filter((item) => notificationModule(item.module) === module.name).slice(0, RECENT_ROWS);
  if (!recent.length) return null;
  return (
    <Section title="Recent activity" action={<SectionLink to={`/${prefix}/activity`}>All activity</SectionLink>}>
      <ul className="divide-y divide-line">
        {recent.map((item) => (
          <NotificationItem key={item.id} item={item} compact />
        ))}
      </ul>
    </Section>
  );
}

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} action={action} />
      {children}
    </Card>
  );
}

const SectionLink = ({ to, children }: { to: string; children: ReactNode }) => (
  <Link to={to} className={quietLink}>
    {children}
  </Link>
);
