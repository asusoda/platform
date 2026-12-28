// Shows the page of a module only while the module is on for the org.
import { PowerOff } from 'lucide-react';
import type { ReactNode } from 'react';
import { useCurrentOrg } from '../lib/org';
import { useModules } from '../lib/queries';
import { Card, EmptyState, LinkButton, PageHeader, PageSkeleton } from './ui';

// The page of an optional module, or a note that the module is off with a link to Explore.
export function ModuleGate({ module, title, children }: { module: string; title: string; children: ReactNode }) {
  const { isOn, isLoading } = useModuleOn(module);
  if (isLoading) return <PageSkeleton />;
  if (isOn) return children;
  return <ModuleOff title={title} />;
}

// A page header and a note that the module is off, with a link to Explore.
export function ModuleOff({ title }: { title: string }) {
  const { prefix } = useCurrentOrg();
  return (
    <>
      <PageHeader title={title} />
      <Card>
        <EmptyState
          icon={PowerOff}
          title={`${title} is off`}
          action={
            <LinkButton variant="primary" to={`/${prefix}/explore`}>
              Open Explore
            </LinkButton>
          }
        >
          Add it on Explore.
        </EmptyState>
      </Card>
    </>
  );
}

// Whether an optional module is on for the current org. True until the states load or when they cannot be read.
// when we dont know, we say its on. worst case the page shows the error of the api. the other way around, a small
// hiccup would tell people their module is off.
function useModuleOn(name: string): { isOn: boolean; isLoading: boolean } {
  const { org } = useCurrentOrg();
  const modules = useModules(org?.id);
  const state = modules.data?.modules.find((module) => module.name === name);
  return { isOn: state?.enabled ?? true, isLoading: !org || modules.isLoading };
}
