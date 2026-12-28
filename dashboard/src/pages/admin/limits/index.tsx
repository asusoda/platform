// Each org, the limits it is near, and its most used limits. A button opens the limits of one org.
import { Gauge, SlidersHorizontal } from 'lucide-react';
import { useState } from 'react';
import { UseBar } from '../../../components/limits';
import { Badge, Button, Card, CardError, Dialog, EmptyState, ListBody, Mono, PageHeader, Table, Td, Th, Tr } from '../../../components/ui';
import { byUse } from '../../../lib/limits';
import type { LimitRow, OrgLimits } from '../../../lib/types';
import { LimitsForm } from './limits-form';
import { useAllLimits } from './use-limits';

const MOST_USED = 2;

export function LimitsPage() {
  const [opened, setOpened] = useState<OrgLimits | null>(null);
  const { data, error, isLoading } = useAllLimits();
  const close = () => setOpened(null);
  return (
    <>
      <PageHeader />
      <Card>
        {error ? <CardError error={error} /> : null}
        <ListBody
          loading={isLoading}
          rows={3}
          isEmpty={!data?.orgs.length}
          empty={data ? <EmptyState icon={Gauge} title="No organizations" /> : null}
        >
          <Table>
            <thead>
              <tr>
                <Th>Organization</Th>
                <Th className="hidden w-1/3 md:table-cell">Most used</Th>
                <Th>
                  <span className="sr-only">Actions</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {data?.orgs.map((row) => (
                <OrgLimitsRow key={row.org.id} row={row} onOpen={() => setOpened(row)} />
              ))}
            </tbody>
          </Table>
        </ListBody>
        <Dialog open={opened !== null} onClose={close} title="Limits" description={opened?.org.name} wide>
          {opened ? <LimitsForm orgLimits={opened} onClose={close} /> : null}
        </Dialog>
      </Card>
    </>
  );
}

function OrgLimitsRow({ row, onOpen }: { row: OrgLimits; onOpen: () => void }) {
  const { org, near, overrides } = row;
  return (
    <Tr>
      <Td className="w-full max-w-0">
        <div className="truncate font-medium">{org.name}</div>
        <div className="flex flex-wrap items-center gap-2">
          <Mono className="truncate">{org.prefix}</Mono>
          {near.length ? <Badge tone="warn">Near {near.length} {near.length === 1 ? 'limit' : 'limits'}</Badge> : null}
          {overrides.length ? <Badge tone="active">{overrides.length} set for this org</Badge> : null}
        </div>
      </Td>
      <Td className="hidden md:table-cell">
        <div className="space-y-2">
          {mostUsed(row.limits).map((limit) => (
            <div key={limit.key}>
              <div className="truncate text-xs">{limit.label}</div>
              <UseBar row={limit} />
            </div>
          ))}
        </div>
      </Td>
      <Td>
        <div className="flex justify-end">
          <Button onClick={onOpen} aria-label={`Limits of ${org.name}`}>
            <SlidersHorizontal className="size-4" />
            <span className="hidden sm:inline">Limits</span>
          </Button>
        </div>
      </Td>
    </Tr>
  );
}

// A limit that is off, or that has no top value, has no share to show.
function mostUsed(limits: LimitRow[]): LimitRow[] {
  const counted = limits.filter((limit) => limit.enabled && limit.value !== null);
  return byUse(counted).slice(0, MOST_USED);
}
