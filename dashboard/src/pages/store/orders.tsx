// The orders of the store, newest first. A click opens the order.
import type { UseQueryResult } from '@tanstack/react-query';
import { ReceiptText } from 'lucide-react';
import { useMemo } from 'react';
import { Badge, Card, CardHeader, EmptyState, ListBody, ShowMore, Table, Td, TextButton, Th, Tr, useShowMore } from '../../components/ui';
import { compact, type Tone, timeAgo } from '../../lib/format';
import type { Order } from '../../lib/types';
import { holdsNothing } from './held-points';

const STATUS_TONE: Record<string, Tone> = {
  pending: 'warn',
  processing: 'active',
  shipped: 'active',
  delivered: 'ok',
  completed: 'ok',
  cancelled: 'muted',
};

export function OrdersTab({ orders, onOpen }: { orders: UseQueryResult<Order[]>; onOpen: (order: Order) => void }) {
  const sorted = useMemo(
    () => [...(orders.data ?? [])].sort((first, second) => second.created_at.localeCompare(first.created_at)),
    [orders.data],
  );
  const page = useShowMore(sorted, null);
  return (
    <Card>
      <CardHeader title="Orders" />
      <ListBody
        error={orders.error}
        loading={orders.isLoading}
        rows={5}
        isEmpty={!sorted.length}
        empty={
          <EmptyState icon={ReceiptText} title="No orders yet">
            Orders show here when members buy products in the member store.
          </EmptyState>
        }
      >
        <Table>
          <thead>
            <tr>
              <Th className="w-16 pr-0">Order</Th>
              <Th>Member</Th>
              <Th className="hidden text-right sm:table-cell">Items</Th>
              <Th className="text-right">Points</Th>
              <Th className="hidden sm:table-cell">Status</Th>
              <Th className="hidden text-right md:table-cell">Placed</Th>
            </tr>
          </thead>
          <tbody>
            {page.shown.map((order) => (
              <OrderRow key={order.id} order={order} onOpen={() => onOpen(order)} />
            ))}
          </tbody>
        </Table>
        <ShowMore list={page} noun="orders" />
      </ListBody>
    </Card>
  );
}

function OrderRow({ order, onOpen }: { order: Order; onOpen: () => void }) {
  const tone = STATUS_TONE[order.status] ?? 'muted';
  return (
    <Tr>
      <Td className="pr-0 text-xs text-muted tabular-nums">#{order.id}</Td>
      <Td className="w-full max-w-0">
        <TextButton tone="row" onClick={onOpen}>
          <span className="block truncate font-medium">{order.user_name}</span>
          <span className="flex min-w-0 items-center gap-2 text-xs text-muted">
            <Badge tone={tone} className="sm:hidden">
              {order.status}
            </Badge>
            <span className="truncate">{order.user_email ?? ''}</span>
          </span>
        </TextButton>
      </Td>
      <Td className="hidden text-right text-muted tabular-nums sm:table-cell">{order.items.reduce((sum, item) => sum + item.quantity, 0)}</Td>
      <Td className="text-right tabular-nums">
        {compact(order.total_amount)}
        {holdsNothing(order) ? <div className="text-xs whitespace-nowrap text-warn">No points held</div> : null}
      </Td>
      <Td className="hidden sm:table-cell">
        <Badge tone={tone}>{order.status}</Badge>
      </Td>
      <Td className="hidden text-right text-xs whitespace-nowrap text-muted md:table-cell">{timeAgo(order.created_at)}</Td>
    </Tr>
  );
}
