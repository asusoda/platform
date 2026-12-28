// The orders of the signed-in member.
import { Badge, Card, CardHeader } from '../../components/ui';
import { compact, timeAgo } from '../../lib/format';
import type { MemberOrder } from './shared';

const STATUS_TONE: Record<string, 'ok' | 'warn' | 'bad' | 'muted'> = {
  pending: 'warn',
  processing: 'warn',
  shipped: 'ok',
  delivered: 'ok',
  cancelled: 'bad',
};

export function OrdersCard({ orders }: { orders: MemberOrder[] }) {
  return (
    <Card>
      <CardHeader title="Your orders" />
      {orders.length ? (
        <ul className="divide-y divide-line">
          {orders.map((order) => (
            <OrderRow key={order.id} order={order} />
          ))}
        </ul>
      ) : (
        <p className="p-4 text-sm text-muted">No orders yet.</p>
      )}
    </Card>
  );
}

function OrderRow({ order }: { order: MemberOrder }) {
  const isHolding = order.points_held > 0 && order.status !== 'delivered';
  return (
    <li className="p-4 text-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium tabular-nums">{compact(order.total_amount)} points</span>
        <Badge tone={STATUS_TONE[order.status] ?? 'muted'}>{order.status}</Badge>
      </div>
      <div className="mt-1 truncate text-xs text-muted">
        {order.items.map((item) => `${item.quantity} x ${item.product_name}`).join(', ')}
      </div>
      <div className="text-xs text-muted">
        {timeAgo(order.created_at)}
        {isHolding ? `, ${compact(order.points_held)} points held` : ''}
      </div>
    </li>
  );
}
