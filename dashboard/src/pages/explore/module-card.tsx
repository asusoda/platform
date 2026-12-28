// One module on the Features tab: title, one line of what it does, what it still needs, its sub-modules and shared
// content, and one action.
import { ArrowUpRight, Plus } from 'lucide-react';
import { Link } from 'react-router';
import { Tooltip } from '../../components/tooltip';
import { Badge, Button, Card } from '../../components/ui';
import { MODULE_PAGES, moduleIcon } from '../../lib/modules';
import type { CatalogModule } from '../../lib/types';
import { ModuleFeeds, SubmoduleSwitches } from './submodule-rows';

type ModuleCardProps = {
  module: CatalogModule;
  prefix: string;
  isBusy: boolean;
  // Turns the module or one of its sub-modules on or off. key is the switch key, such as points or points.store.
  onSwitch: (key: string, isOn: boolean) => void;
  // Asks first, then turns the module off.
  onRemove: () => void;
};

export function ModuleCard({ module, prefix, isBusy, onSwitch, onRemove }: ModuleCardProps) {
  const page = MODULE_PAGES[module.name];
  const Icon = moduleIcon(module.name);
  return (
    <Card className="flex flex-col" data-module={module.name}>
      <div className="flex min-h-32 flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-3">
          <Link
            to={`/${prefix}/explore/${module.name}`}
            className="flex min-w-0 items-center gap-2 rounded-sm text-sm font-semibold underline-offset-2 hover:underline"
          >
            <Icon className="size-4 shrink-0 text-muted" />
            <h3 className="truncate">{module.title}</h3>
          </Link>
          {module.enabled && page ? (
            <Tooltip label={`Open ${module.title}`} side="top">
              <Link to={`/${prefix}/${page}`} aria-label={`Open ${module.title}`} className="text-muted transition-colors hover:text-fg">
                <ArrowUpRight className="size-4" />
              </Link>
            </Tooltip>
          ) : null}
        </div>
        <p className="mt-1 line-clamp-2 text-sm text-pretty text-muted">{module.description}</p>
        {module.enabled && module.limits.length ? <LimitsBadge module={module} prefix={prefix} /> : null}
        <div className="mt-auto flex items-center justify-between gap-3 pt-4">
          <MissingNeeds module={module} prefix={prefix} />
          <ModuleAction module={module} isBusy={isBusy} onAdd={() => onSwitch(module.name, true)} onRemove={onRemove} />
        </div>
      </div>
      <SubmoduleSwitches module={module} isBusy={isBusy} onSwitch={onSwitch} />
      <ModuleFeeds module={module} prefix={prefix} />
    </Card>
  );
}

function LimitsBadge({ module, prefix }: { module: CatalogModule; prefix: string }) {
  const { limits } = module;
  return (
    <div className="mt-2">
      <Tooltip label={limits.map((limit) => limit.label).join(', ')} side="top">
        <Link to={`/${prefix}/settings#limits`} className="inline-flex">
          <Badge>
            {limits.length} {limits.length === 1 ? 'limit' : 'limits'}
          </Badge>
        </Link>
      </Tooltip>
    </div>
  );
}

// What the org must connect before the module works. The empty span keeps the button on the right.
function MissingNeeds({ module, prefix }: { module: CatalogModule; prefix: string }) {
  const missing = module.needs.filter((need) => !need.connected && !need.optional);
  if (!missing.length) return <span />;
  return (
    <Link to={`/${prefix}/explore?tab=integrations`} className="truncate text-xs text-warn hover:underline">
      Needs {missing.map((need) => need.label).join(', ')}
    </Link>
  );
}

type ActionProps = { module: CatalogModule; isBusy: boolean; onAdd: () => void; onRemove: () => void };

function ModuleAction({ module, isBusy, onAdd, onRemove }: ActionProps) {
  if (!module.switchable) return <span className="shrink-0 text-xs text-muted">Included</span>;
  if (module.enabled) {
    return (
      <Button variant="ghost" size="sm" disabled={isBusy} onClick={onRemove}>
        Remove
      </Button>
    );
  }
  return (
    <Button size="sm" disabled={isBusy || !module.ready} onClick={onAdd}>
      <Plus className="size-3.5" /> Add
    </Button>
  );
}
