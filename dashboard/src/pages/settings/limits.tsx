// The org's limits: its own ones and the ones of shared services, with what the org uses of each.
import { LimitTable } from '../../components/limits';
import { Card, CardError, CardHeader, DocsLink, SkeletonRows } from '../../components/ui';
import { byUse, PAID_BY } from '../../lib/limits';
import { useLimits } from '../../lib/queries';
import type { LimitRow } from '../../lib/types';

export function LimitsSection({ orgId }: { orgId: number }) {
  const limits = useLimits(orgId);
  const rows = limits.data?.limits ?? [];
  return (
    <Card>
      <CardHeader title="Limits" hint="Set by the Platform superadmin." action={<DocsLink page="codebase/limits" />} />
      {limits.error ? <CardError error={limits.error} /> : null}
      {limits.isLoading ? <SkeletonRows rows={3} /> : null}
      <LimitGroup paidBy="org" rows={rows} />
      <LimitGroup paidBy="metered" rows={rows} />
    </Card>
  );
}

function LimitGroup({ paidBy, rows }: { paidBy: 'org' | 'metered'; rows: LimitRow[] }) {
  const own = rows.filter((row) => row.paid_by === paidBy);
  if (!own.length) return null;
  const { title, text } = PAID_BY[paidBy];
  return (
    <div>
      <h3 className="border-t border-line px-4 pt-3 pb-1 text-xs font-semibold tracking-wide text-muted uppercase" title={text}>
        {title}
      </h3>
      <LimitTable rows={byUse(own)} />
    </div>
  );
}
