// Each container and host process on the server, from the host agent, and who owns it.
import { Container } from 'lucide-react';
import { useState } from 'react';
import { Badge, Card, CardError, Dialog, EmptyState, PageHeader, SkeletonRows } from '../../../components/ui';
import type { ServerService } from '../../../lib/types';
import { useAdminOrgs } from '../use-orgs';
import { ServiceControls } from './service-controls';
import { ServiceTable } from './service-table';
import { useServices, useSetOwner } from './use-services';

export function ServicesPage() {
  const [opened, setOpened] = useState<ServerService | null>(null);
  const { data, error, isLoading } = useServices();
  const orgs = useAdminOrgs().data ?? [];
  const setOwner = useSetOwner();
  const agent = data?.agent;
  const services = data?.services ?? [];
  const shownError = error ?? setOwner.error;
  return (
    <>
      <PageHeader
        description={agent && !agent.stale ? `${services.length} on the server` : undefined}
        action={agent?.stale ? <Badge tone="warn">Agent stopped</Badge> : null}
      />
      <Card>
        {shownError ? <CardError error={shownError} /> : null}
        {isLoading ? <SkeletonRows rows={3} /> : null}
        {data && !agent ? <EmptyState icon={Container} title="No host agent" /> : null}
        {data && agent && !services.length ? <EmptyState icon={Container} title="No services" /> : null}
        {services.length ? (
          <ServiceTable
            services={services}
            orgs={orgs}
            isBusy={setOwner.isPending}
            onOpen={setOpened}
            onOwner={(name, value) => setOwner.mutate({ name, value })}
          />
        ) : null}
        <Dialog
          open={opened !== null}
          onClose={() => setOpened(null)}
          title={opened?.name ?? ''}
          description={opened?.domains.join(', ') || undefined}
          wide
        >
          {opened ? <ServiceControls service={opened} /> : null}
        </Dialog>
      </Card>
    </>
  );
}
