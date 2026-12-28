// The rows inside a module card: a switch for each sub-module, and the feeds that a module can add.
import { Plus } from 'lucide-react';
import type { ReactNode } from 'react';
import { Badge, LinkButton, Switch } from '../../components/ui';
import { MODULE_PAGES } from '../../lib/modules';
import type { CatalogModule, FeedPreset } from '../../lib/types';
import { useFeedPresets } from '../feeds/use-feeds';

type SwitchesProps = { module: CatalogModule; isBusy: boolean; onSwitch: (key: string, isOn: boolean) => void };

// The sub-modules of a module, each with its own switch. A switch works only while the module is on.
export function SubmoduleSwitches({ module, isBusy, onSwitch }: SwitchesProps) {
  return (
    <>
      {module.submodules.map((submodule) => (
        <SubmoduleRow
          key={submodule.key}
          title={submodule.title}
          meta={module.enabled ? undefined : 'Add the feature first'}
          action={
            <Switch
              checked={submodule.enabled}
              disabled={isBusy || !module.enabled}
              label={`${submodule.title} on`}
              onChange={(isOn) => onSwitch(submodule.key, isOn)}
            />
          }
        />
      ))}
    </>
  );
}

// The feeds that the org's sub-modules offer. Only Feeds has them, and only while it is on.
export function ModuleFeeds({ module, prefix }: { module: CatalogModule; prefix: string }) {
  if (!module.enabled || module.name !== 'feeds') return null;
  return <FeedRows module={module} prefix={prefix} />;
}

function FeedRows({ module, prefix }: { module: CatalogModule; prefix: string }) {
  const presets = useFeedPresets(prefix);
  const feeds = (presets.data ?? []).filter((preset) => preset.module === module.name);
  return (
    <>
      {feeds.map((feed) => (
        <SubmoduleRow
          key={`${feed.submodule}/${feed.key}`}
          title={feed.title}
          meta={`every ${feed.every_hours}h`}
          action={feed.added ? <Badge tone="ok">Added</Badge> : <AddFeedLink module={module} prefix={prefix} feed={feed} />}
        />
      ))}
    </>
  );
}

// The page of each kind of feed
const KIND_PAGES: Record<string, string> = { github_jobs: 'job-alerts', hackathons: 'hackathons' };

// Opens the new feed form on the feed's page, filled with this feed.
function AddFeedLink({ module, prefix, feed }: { module: CatalogModule; prefix: string; feed: FeedPreset }) {
  const page = KIND_PAGES[feed.kind] ?? MODULE_PAGES[module.name];
  const preset = encodeURIComponent(`${feed.submodule}/${feed.key}`);
  return (
    <LinkButton size="sm" to={`/${prefix}/${page}?new=${preset}`}>
      <Plus className="size-3.5" /> Add
    </LinkButton>
  );
}

function SubmoduleRow({ title, meta, action }: { title: string; meta?: string; action: ReactNode }) {
  return (
    <div className="flex min-h-9 items-center gap-2 border-t border-line px-4 py-1.5 text-sm">
      <span className="min-w-0 flex-1 truncate">{title}</span>
      {meta ? <span className="shrink-0 text-xs text-muted tabular-nums">{meta}</span> : null}
      {action}
    </div>
  );
}
