// The Explore page: everything an org can add. Features (modules), shared content (submodules) it subscribes to, and
// services it connects.
import { type ComponentType, useDeferredValue, useState } from 'react';
import { TabBar, useTabParam } from '../../components/tabs';
import { PageHeader, SearchInput } from '../../components/ui';
import { FeaturesTab } from './features-tab';
import { IntegrationsTab } from './integrations-tab';
import { SharedTab } from './shared-tab';

const TABS = [
  { id: 'features', label: 'Features' },
  { id: 'shared', label: 'Shared' },
  { id: 'integrations', label: 'Integrations' },
] as const;

type TabId = (typeof TABS)[number]['id'];

// The tab ids before the rename, from old links and notifications
const ALIASES = { modules: 'features', submodules: 'shared' } as const;

const PANELS: Record<TabId, { search: string; Panel: ComponentType<{ search: string }> }> = {
  features: { search: 'Search features', Panel: FeaturesTab },
  shared: { search: 'Search shared content', Panel: SharedTab },
  integrations: { search: 'Search integrations', Panel: IntegrationsTab },
};

export function ExplorePage() {
  const [tab, setTab] = useTabParam(TABS, ALIASES);
  const [text, setText] = useState('');
  const search = useDeferredValue(text);
  const { search: placeholder, Panel } = PANELS[tab];
  return (
    <>
      <PageHeader />
      <TabBar
        label="Explore"
        tabs={TABS}
        value={tab}
        onChange={setTab}
        action={
          <SearchInput
            className="w-full sm:w-64"
            placeholder={placeholder}
            aria-label="Search"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        }
      />
      <Panel search={search} />
    </>
  );
}
