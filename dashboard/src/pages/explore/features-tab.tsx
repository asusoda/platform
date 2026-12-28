// The Features tab: a card for each module, in category sections.
import { SearchX } from 'lucide-react';
import { useState } from 'react';
import { Card, EmptyState, ErrorAbove, PageError, PageSkeleton } from '../../components/ui';
import { matchesModule } from '../../lib/modules';
import { useCurrentOrg } from '../../lib/org';
import { useModuleCatalog } from '../../lib/queries';
import type { CatalogModule } from '../../lib/types';
import { ModuleCard } from './module-card';
import { RemoveModuleDialog } from './remove-module-dialog';
import { useModuleSwitch } from './use-module-switch';

// The section of the layers, such as Hosting, after the categories. It matches the Apps section of the sidebar.
const APPS = 'Apps';

export function FeaturesTab({ search }: { search: string }) {
  const { org, prefix } = useCurrentOrg();
  const catalog = useModuleCatalog(prefix);
  const [removing, setRemoving] = useState<CatalogModule | null>(null);
  const change = useModuleSwitch(org?.id, prefix, () => setRemoving(null));

  if (catalog.isLoading || !org) return <PageSkeleton />;
  if (catalog.error || !catalog.data) return <PageError error={catalog.error ?? 'No data'} retry={() => void catalog.refetch()} />;

  const { categories, modules, layers } = catalog.data;
  const all = [...modules, ...layers.map((layer) => ({ ...layer, category: APPS }))];
  const found = all.filter((module) => matchesModule(module, search));
  const sections = [...categories, APPS]
    .map((category) => ({ category, modules: found.filter((module) => module.category === category) }))
    .filter((section) => section.modules.length);
  return (
    <>
      <ErrorAbove error={change.error} />
      {found.length ? null : (
        <Card>
          <EmptyState icon={SearchX} title="No feature matches" />
        </Card>
      )}
      <div className="space-y-8">
        {sections.map((section) => (
          <section key={section.category} aria-label={section.category}>
            <h2 className="mb-3 text-xs font-medium tracking-wide text-muted uppercase">{section.category}</h2>
            <div className="grid items-start gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {section.modules.map((module) => (
                <ModuleCard
                  key={module.name}
                  module={module}
                  prefix={prefix}
                  isBusy={change.isPending}
                  onSwitch={(key, isOn) => change.mutate({ key, isOn })}
                  onRemove={() => setRemoving(module)}
                />
              ))}
            </div>
          </section>
        ))}
      </div>
      <RemoveModuleDialog
        module={removing}
        isBusy={change.isPending}
        onClose={() => setRemoving(null)}
        onRemove={(module) => change.mutate({ key: module.name, isOn: false })}
      />
    </>
  );
}
