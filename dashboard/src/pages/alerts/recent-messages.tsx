// The last messages that Platform sent or tried to send, newest first, with the error of each failed one.
import { Badge, Card, CardHeader, Dot, EmptyState, Table, Td, Th, Tr } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import type { Delivery } from '../../lib/types';

const SOURCES: Record<Delivery['source'], string> = { event: 'Event', feed: 'Feed', leetcode: 'LeetCode', test: 'Test' };

// names gives the name of each destination by its id.
export function RecentMessages({ deliveries, names }: { deliveries: Delivery[]; names: Map<number, string> }) {
  return (
    <Card>
      <CardHeader title="Recent messages" />
      {deliveries.length ? (
        <Table>
          <thead>
            <tr>
              <Th>Message</Th>
              <Th className="hidden sm:table-cell">Destination</Th>
              <Th className="w-24 text-right">Sent</Th>
            </tr>
          </thead>
          <tbody>
            {deliveries.map((delivery) => (
              <Tr key={delivery.id}>
                <Td className="max-w-0">
                  <Message delivery={delivery} />
                </Td>
                <Td className="hidden max-w-0 truncate text-muted sm:table-cell">{destinationName(delivery, names)}</Td>
                <Td className="text-right whitespace-nowrap text-muted">{timeAgo(delivery.created_at)}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <EmptyState title="No messages yet" />
      )}
    </Card>
  );
}

function Message({ delivery }: { delivery: Delivery }) {
  return (
    <>
      <div className="flex min-w-0 items-center gap-2">
        <Dot tone={delivery.status === 'sent' ? 'ok' : 'bad'} />
        <span className="hidden sm:inline-flex">
          <Badge>{SOURCES[delivery.source]}</Badge>
        </span>
        {delivery.message_url ? (
          <a href={delivery.message_url} target="_blank" rel="noreferrer" className="truncate underline-offset-2 hover:underline">
            {delivery.title}
          </a>
        ) : (
          <span className="truncate">{delivery.title}</span>
        )}
      </div>
      {delivery.error ? (
        <div className="mt-1 truncate text-xs text-bad" title={delivery.error}>
          {delivery.error}
        </div>
      ) : null}
    </>
  );
}

// A message with no destination came from the bot, or from an older feed that has its own webhook.
function destinationName(delivery: Delivery, names: Map<number, string>): string {
  if (delivery.destination_id !== null) return names.get(delivery.destination_id) ?? '-';
  return delivery.source === 'leetcode' ? 'Bot' : 'Own webhook';
}
