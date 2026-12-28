// The orgs that may write knowledge every org can search. KNOWLEDGE_PUBLISHERS in .env adds orgs that this page
// cannot remove.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2 } from 'lucide-react';
import { Badge, Card, CardError, EmptyState, ListBody, Mono, PageHeader, Switch, Table, Td, Th, Tr } from '../../components/ui';
import { api, send } from '../../lib/api';
import type { SuperadminOrg } from '../../lib/types';
import { useAdminOrgs } from './use-orgs';

type Publisher = { org_id: number; prefix: string; source: 'env' | 'superadmin' };
type Publishers = { publishers: Publisher[] };

const PUBLISHERS_PATH = '/api/superadmin/publishers';
const PUBLISHERS_KEY = ['superadmin-publishers'];

export function PublishersPage() {
  const orgs = useAdminOrgs();
  const publishers = useQuery({ queryKey: PUBLISHERS_KEY, queryFn: () => api<Publishers>(PUBLISHERS_PATH) });
  const change = useChangePublisher();
  const byOrg = new Map((publishers.data?.publishers ?? []).map((publisher) => [publisher.org_id, publisher]));
  const error = publishers.error ?? orgs.error ?? change.error;
  return (
    <>
      <PageHeader />
      <Card>
        {error ? <CardError error={error} /> : null}
        <ListBody
          loading={publishers.isLoading || orgs.isLoading}
          rows={3}
          isEmpty={!orgs.data?.length}
          empty={<EmptyState icon={Building2} title="No organizations" />}
        >
          <Table>
            <thead>
              <tr>
                <Th>Organization</Th>
                <Th className="text-right">Publisher</Th>
              </tr>
            </thead>
            <tbody>
              {orgs.data?.map((org) => (
                <PublisherRow
                  key={org.id}
                  org={org}
                  publisher={byOrg.get(org.id)}
                  isBusy={change.isPending}
                  onSwitch={(isOn) => change.mutate({ orgId: org.id, isOn })}
                />
              ))}
            </tbody>
          </Table>
        </ListBody>
      </Card>
    </>
  );
}

type RowProps = { org: SuperadminOrg; publisher: Publisher | undefined; isBusy: boolean; onSwitch: (isOn: boolean) => void };

function PublisherRow({ org, publisher, isBusy, onSwitch }: RowProps) {
  const isFromEnv = publisher?.source === 'env';
  return (
    <Tr>
      <Td className="w-full max-w-0">
        <div className="truncate font-medium">{org.name}</div>
        <Mono className="truncate">{org.prefix}</Mono>
      </Td>
      <Td>
        <div className="flex items-center justify-end gap-2">
          {isFromEnv ? <Badge>Set in .env</Badge> : null}
          <Switch checked={Boolean(publisher)} disabled={isFromEnv || isBusy} onChange={onSwitch} label={`${org.name} is a publisher`} />
        </div>
      </Td>
    </Tr>
  );
}

// The answer is the new list, so no refetch is needed.
function useChangePublisher() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ orgId, isOn }: { orgId: number; isOn: boolean }) =>
      send<Publishers>(`${PUBLISHERS_PATH}/${orgId}`, 'PUT', { publisher: isOn }),
    onSuccess: (body) => client.setQueryData(PUBLISHERS_KEY, body),
  });
}
