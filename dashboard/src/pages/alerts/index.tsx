// The Alerts page: the destinations of the org, which event goes where, and the last messages.
import { Megaphone, Plus } from 'lucide-react';
import { useState } from 'react';
import { Button, Card, CardHeader, Dialog, EmptyState, ErrorAbove, ErrorNote, ListBody, PageHeader } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import type { Destination } from '../../lib/types';
import { DestinationForm } from './destination-form';
import { DestinationRow } from './destination-row';
import { RecentMessages } from './recent-messages';
import { RoutesCard } from './routes-card';
import { useAlerts, useRecentMessages } from './use-alerts';

export function AlertsPage() {
  const { prefix } = useCurrentOrg();
  // null: the dialog is closed; 'new': a new destination; a destination: edit it
  const [editing, setEditing] = useState<Destination | 'new' | null>(null);
  const alerts = useAlerts(prefix);
  const recent = useRecentMessages(prefix);
  const list = alerts.data;
  const destinations = list?.webhooks ?? [];
  const eventLabels = new Map(list?.events.map((event) => [event.key, event.label]));
  const destinationNames = new Map(destinations.map((destination) => [destination.id, destination.name]));
  const close = () => setEditing(null);

  return (
    <>
      <PageHeader
        action={
          <Button variant="primary" disabled={!list?.secrets_key} onClick={() => setEditing('new')}>
            <Plus className="size-4" /> New destination
          </Button>
        }
      />
      <ErrorAbove error={alerts.error} />
      {list && !list.secrets_key ? (
        <div className="mb-4 rounded-md bg-warn/10 px-3 py-2 text-sm text-warn" role="status">
          SECRETS_KEY is not set on the API, so destination URLs cannot be saved.
        </div>
      ) : null}
      <div className="grid gap-6">
        <Card>
          <CardHeader
            title="Destinations"
            hint={list ? `${destinations.length} ${destinations.length === 1 ? 'destination' : 'destinations'}` : undefined}
          />
          <ListBody
            loading={alerts.isLoading}
            isEmpty={!destinations.length}
            empty={
              <EmptyState icon={Megaphone} title="No destinations">
                Add a Discord channel webhook.
              </EmptyState>
            }
          >
            {destinations.map((destination) => (
              <DestinationRow
                key={destination.id}
                prefix={prefix}
                destination={destination}
                eventLabels={eventLabels}
                onEdit={() => setEditing(destination)}
              />
            ))}
          </ListBody>
        </Card>
        {list && (destinations.length || list.feeds.length) ? <RoutesCard list={list} /> : null}
        {recent.error ? <ErrorNote error={recent.error} /> : null}
        {recent.data ? <RecentMessages deliveries={recent.data.deliveries} names={destinationNames} /> : null}
      </div>
      <Dialog
        open={editing !== null}
        onClose={close}
        title={editing === 'new' ? 'New destination' : `Edit ${editing?.name ?? ''}`}
        wide
      >
        {list && editing !== null ? (
          <DestinationForm prefix={prefix} list={list} destination={editing === 'new' ? null : editing} onDone={close} />
        ) : null}
      </Dialog>
    </>
  );
}
