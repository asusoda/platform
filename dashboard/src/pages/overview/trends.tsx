// Daily charts of what happened in the org: actions, jobs, points, orders, knowledge and alerts.
import { useState } from 'react';
import { DailyBars } from '../../components/charts';
import { Card, CardError, CardHeader, cx, Segmented, Skeleton } from '../../components/ui';
import { compact } from '../../lib/format';
import { useTrends } from '../../lib/queries';
import type { TrendSeries } from '../../lib/types';

const RANGES = [7, 30, 90] as const;
type Range = (typeof RANGES)[number];

const CHART_GRID = 'grid gap-px bg-line sm:grid-cols-2 lg:grid-cols-3';

export function TrendsCard({ prefix }: { prefix: string }) {
  const [days, setDays] = useState<Range>(30);
  const { data, isLoading, error } = useTrends(prefix, days);
  return (
    <Card className="mt-6">
      <CardHeader
        title="Activity over time"
        hint="Per day, UTC"
        action={
          <Segmented label="Range" value={days} onChange={setDays} options={RANGES.map((range) => ({ value: range, label: `${range}d` }))} />
        }
      />
      <TrendsBody series={data?.series} error={error} isLoading={isLoading} />
    </Card>
  );
}

function TrendsBody({ series, error, isLoading }: { series?: TrendSeries[]; error: unknown; isLoading: boolean }) {
  if (error) return <CardError error={error} />;
  if (isLoading || !series) return <TrendsSkeleton />;
  return (
    <div className={CHART_GRID}>
      {series.map((trend, index) => (
        <TrendChart key={trend.key} trend={trend} className={index === series.length - 1 ? fillRow(series.length) : undefined} />
      ))}
    </div>
  );
}

function TrendChart({ trend, className }: { trend: TrendSeries; className?: string }) {
  return (
    <div className={cx('bg-panel p-4', className)}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm text-muted">{trend.title}</span>
        {trend.failed ? <span className="text-xs text-bad">{compact(trend.failed)} failed</span> : null}
      </div>
      <div className="mt-1 mb-3 text-xl font-semibold tabular-nums">
        {compact(trend.total)} <span className="text-xs font-normal text-muted">{trend.unit}</span>
      </div>
      <DailyBars days={trend.days} unit={trend.unit} label={trend.title} />
    </div>
  );
}

function TrendsSkeleton() {
  return (
    <div className={CHART_GRID}>
      {[0, 1, 2].map((index) => (
        <div key={index} className="space-y-3 bg-panel p-4">
          <Skeleton className="h-4 w-32" />
          <Skeleton className="h-18 w-full" />
        </div>
      ))}
    </div>
  );
}

// The last chart fills the rest of its row, so the grid shows no empty cell at 2 or 3 columns.
const SM_FILL = ['', 'sm:col-span-2'];
const LG_FILL = ['lg:col-span-1', 'lg:col-span-3', 'lg:col-span-2'];
const fillRow = (count: number) => cx(SM_FILL[count % 2], LG_FILL[count % 3]);
