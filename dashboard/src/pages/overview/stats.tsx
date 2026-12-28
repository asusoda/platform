// The row of counts at the top of the Overview.
import { Coins, Cpu, Database, ShoppingBag, Users } from 'lucide-react';
import type { ComponentType } from 'react';
import { Stat, StatGrid } from '../../components/ui';
import { compact } from '../../lib/format';
import type { Overview } from '../../lib/types';

// One row of the grid.
const MAX_STATS = 4;

type OverviewStat = {
  label: string;
  value: string | number;
  sub?: string;
  icon: ComponentType<{ className?: string }>;
  // The stat shows only when this module is on
  module?: string;
};

export function OverviewStats({ overview }: { overview: Overview }) {
  const stats = listStats(overview.sections).filter((stat) => !stat.module || isModuleOn(overview, stat.module));
  return (
    <StatGrid>
      {stats.slice(0, MAX_STATS).map(({ label, value, sub, icon: Icon }) => (
        <Stat key={label} label={label} value={value} sub={sub} icon={<Icon className="size-4" />} />
      ))}
    </StatGrid>
  );
}

// A module missing from the list is always on.
export const isModuleOn = (overview: Overview, name: string) =>
  overview.modules.find((module) => module.name === name)?.enabled ?? true;

function listStats({ members, points, godfather, knowledge, storefront }: Overview['sections']): OverviewStat[] {
  return [
    { label: 'Members', value: compact(members.total), icon: Users },
    { module: 'points', label: 'Points', value: compact(points.total), sub: `${compact(points.last_30_days)} in the last 30 days`, icon: Coins },
    { module: 'godfather', label: 'Pods', value: godfather.pods.length, sub: `${godfather.sessions.length} upcoming sessions`, icon: Cpu },
    { module: 'knowledge', label: 'Knowledge sources', value: compact(knowledge.sources), icon: Database },
    { module: 'points.store', label: 'Open orders', value: storefront.pending_orders, icon: ShoppingBag },
  ];
}
