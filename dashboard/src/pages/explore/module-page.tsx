// The page of one module: its switch, what it needs, its sub-modules, limits, tools and recent activity.
import { ArrowUpRight, SearchX } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { useParams } from 'react-router';
import {
  BackLink,
  Badge,
  Card,
  EmptyState,
  ErrorAbove,
  LinkButton,
  PageError,
  PageHeader,
  PageSkeleton,
  Switch,
} from '../../components/ui';
import { MODULE_PAGES, moduleDocs, moduleIcon } from '../../lib/modules';
import { useCurrentOrg } from '../../lib/org';
import { useModuleCatalog } from '../../lib/queries';
import type { CatalogModule } from '../../lib/types';
import { LimitsSection, NeedsSection, RecentSection, SubmodulesSection, ToolsSection } from './module-sections';
import { RemoveModuleDialog } from './remove-module-dialog';
import { useModuleSwitch } from './use-module-switch';

export function ModulePage() {
  const { module: name = '' } = useParams();
  const { org, prefix } = useCurrentOrg();
  const catalog = useModuleCatalog(prefix);
  if (catalog.isLoading || !org) return <PageSkeleton />;
  if (catalog.error || !catalog.data) {
    return (
      <PageWithoutModule name={name} prefix={prefix}>
        <PageError error={catalog.error ?? 'No data'} retry={() => void catalog.refetch()} />
      </PageWithoutModule>
    );
  }
  const module = [...catalog.data.modules, ...catalog.data.layers].find((candidate) => candidate.name === name);
  if (!module) {
    return (
      <PageWithoutModule name={name} prefix={prefix}>
        <Card>
          <EmptyState icon={SearchX} title="No such module" />
        </Card>
      </PageWithoutModule>
    );
  }
  return <ModuleDetails module={module} orgId={org.id} prefix={prefix} />;
}

// The page when there is no module to show: the name from the address, and the reason.
function PageWithoutModule({ name, prefix, children }: { name: string; prefix: string; children: ReactNode }) {
  return (
    <>
      <BackToExplore prefix={prefix} />
      <PageHeader title={name} />
      {children}
    </>
  );
}

function ModuleDetails({ module, orgId, prefix }: { module: CatalogModule; orgId: number; prefix: string }) {
  const [isRemoving, setIsRemoving] = useState(false);
  const change = useModuleSwitch(orgId, prefix, () => setIsRemoving(false));
  const setModule = (isOn: boolean) => change.mutate({ key: module.name, isOn });
  const Icon = moduleIcon(module.name);
  return (
    <>
      <BackToExplore prefix={prefix} />
      <PageHeader
        title={
          <span className="flex items-center gap-2.5">
            <Icon className="size-5 text-muted" />
            {module.title}
          </span>
        }
        description={module.description}
        docs={moduleDocs(module.name)}
        action={
          <>
            <OpenPageLink module={module} prefix={prefix} />
            <ModuleSwitch module={module} isBusy={change.isPending} onChange={(isOn) => (isOn ? setModule(true) : setIsRemoving(true))} />
          </>
        }
      />
      <ErrorAbove error={change.error} />
      <div className="grid gap-6">
        <NeedsSection module={module} prefix={prefix} />
        <SubmodulesSection module={module} prefix={prefix} isBusy={change.isPending} onSwitch={(key, isOn) => change.mutate({ key, isOn })} />
        {module.enabled ? (
          <>
            <LimitsSection module={module} orgId={orgId} prefix={prefix} />
            <ToolsSection module={module} prefix={prefix} />
            <RecentSection module={module} prefix={prefix} />
          </>
        ) : null}
      </div>
      <RemoveModuleDialog
        module={isRemoving ? module : null}
        isBusy={change.isPending}
        onClose={() => setIsRemoving(false)}
        onRemove={() => setModule(false)}
      />
    </>
  );
}

const BackToExplore = ({ prefix }: { prefix: string }) => <BackLink to={`/${prefix}/explore`}>Explore</BackLink>;

function OpenPageLink({ module, prefix }: { module: CatalogModule; prefix: string }) {
  const page = MODULE_PAGES[module.name];
  if (!module.enabled || !page) return null;
  return (
    <LinkButton to={`/${prefix}/${page}`}>
      Open <ArrowUpRight className="size-4" />
    </LinkButton>
  );
}

function ModuleSwitch({ module, isBusy, onChange }: { module: CatalogModule; isBusy: boolean; onChange: (isOn: boolean) => void }) {
  if (!module.switchable) return <Badge>Included</Badge>;
  // A module that is not ready can go off, but not on.
  const isBlocked = !module.enabled && !module.ready;
  return (
    <span className="flex h-8 items-center gap-2 text-sm text-muted">
      {module.enabled ? 'On' : 'Off'}
      <Switch checked={module.enabled} disabled={isBusy || isBlocked} label={`${module.title} on`} onChange={onChange} />
    </span>
  );
}
