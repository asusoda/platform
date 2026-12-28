// The Integrations tab: the outside services the org connects, their keys and the modules that use them.
import { SearchX } from 'lucide-react';
import { Card, EmptyState, ErrorAbove, ErrorNote, PageSkeleton } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { useIntegrations } from '../../lib/queries';
import { matchesSearch } from '../../lib/search';
import type { Integration } from '../../lib/types';
import { IntegrationCard } from './integration-card';

// The group of these integrations is Accounts. Every other one is a service.
const ACCOUNTS = ['discord', 'github', 'google', 'notion', 'runpod'];

export function IntegrationsTab({ search }: { search: string }) {
  const { prefix } = useCurrentOrg();
  const { data, isLoading, error } = useIntegrations(prefix);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorNote error={error ?? 'No data'} />;
  const found = data.integrations.filter(({ key, title, description }) => matchesSearch(search, [key, title, description]));
  return (
    <>
      <ErrorAbove error={data.secrets_key ? null : 'SECRETS_KEY is not set on the API, so keys cannot be saved.'} />
      {found.length ? null : (
        <Card>
          <EmptyState icon={SearchX} title="No integration matches" />
        </Card>
      )}
      <div className="space-y-8">
        {groupIntegrations(found).map((group) => (
          <section key={group.title} aria-label={group.title}>
            <h2 className="mb-3 text-xs font-medium tracking-wide text-muted uppercase">{group.title}</h2>
            <div className="grid items-start gap-4 md:grid-cols-2">
              {group.integrations.map((integration) => (
                <IntegrationCard
                  key={integration.key}
                  prefix={prefix}
                  integration={integration}
                  canSave={data.secrets_key}
                  oauth={data.oauth?.[integration.key]}
                />
              ))}
            </div>
          </section>
        ))}
      </div>
    </>
  );
}

// The two groups of cards, in order. A group with nothing in it is left out.
function groupIntegrations(integrations: Integration[]): { title: string; integrations: Integration[] }[] {
  const isAccount = (integration: Integration) => ACCOUNTS.includes(integration.key);
  return [
    { title: 'Accounts', integrations: integrations.filter(isAccount) },
    { title: 'Services', integrations: integrations.filter((integration) => !isAccount(integration)) },
  ].filter((group) => group.integrations.length);
}
