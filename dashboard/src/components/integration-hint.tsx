// Tells the officer which integrations a page still needs.
import { Plug } from 'lucide-react';
import { useCurrentOrg } from '../lib/org';
import { useIntegrations } from '../lib/queries';
import { BannerLink } from './ui';

// A line that names the integrations this page needs and the org has not connected, with a link to connect them.
export function IntegrationHint({ keys }: { keys: string[] }) {
  const { prefix } = useCurrentOrg();
  const { data } = useIntegrations(prefix);
  const missing = (data?.integrations ?? []).filter((integration) => keys.includes(integration.key) && !integration.source);
  if (!missing.length) return null;
  return (
    <BannerLink to={`/${prefix}/explore?tab=integrations`} icon={Plug} label="Integrations">
      Connect {missing.map((integration) => integration.title).join(' and ')} to use this page.
    </BannerLink>
  );
}
