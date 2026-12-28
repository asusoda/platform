// Each event and feed, and the destinations it goes to. Events with no destination show only in Activity.
import { Badge, Card, CardHeader, Table, Td, Th, Tr } from '../../components/ui';
import type { AlertFeed, AlertList } from '../../lib/types';

export function RoutesCard({ list }: { list: AlertList }) {
  return (
    <Card>
      <CardHeader title="Routes" />
      <Table>
        <thead>
          <tr>
            <Th>Event</Th>
            <Th>Goes to</Th>
          </tr>
        </thead>
        <tbody>
          {listRoutes(list).map((route) => (
            <Tr key={route.key}>
              <Td className="w-1/2 max-w-0 truncate">{route.label}</Td>
              <Td className="max-w-0">
                <div className="flex flex-wrap gap-1">
                  {route.destinations.length ? (
                    route.destinations.map((name) => <Badge key={name}>{name}</Badge>)
                  ) : (
                    <span className="text-xs text-muted">Activity only</span>
                  )}
                </div>
              </Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

// key is unique across events and feeds. destinations holds names.
type Route = { key: string; label: string; destinations: string[] };

function listRoutes(list: AlertList): Route[] {
  const active = list.webhooks.filter((destination) => destination.enabled);
  const events = list.events.map((event) => ({
    key: `event:${event.key}`,
    label: event.label,
    destinations: active.filter((destination) => destination.events.includes(event.key)).map((destination) => destination.name),
  }));
  const feeds = list.feeds.map((feed) => ({
    key: `feed:${feed.key}`,
    label: `Feed ${feed.key}`,
    destinations: feedDestinations(feed, list),
  }));
  return [...events, ...feeds];
}

function feedDestinations(feed: AlertFeed, list: AlertList): string[] {
  if (feed.destination_id === null) return feed.webhook_set ? ['Own webhook'] : [];
  const destination = list.webhooks.find((destination) => destination.id === feed.destination_id);
  return [destination?.name ?? '-'];
}
