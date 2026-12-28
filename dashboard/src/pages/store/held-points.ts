// The points that orders hold: taken from the member at checkout, and given back when the order is cancelled.
import { compact } from '../../lib/format';
import type { Order } from '../../lib/types';

type OrderPoints = Pick<Order, 'points_held' | 'status'>;

const OPEN_STATUSES = new Set(['pending', 'processing', 'shipped']);

// True while an officer still has to act on the order.
export const isOpen = (order: OrderPoints) => OPEN_STATUSES.has(order.status);

// True for an open order that holds no points: a member order placed before orders held points.
export const holdsNothing = (order: OrderPoints) => order.points_held <= 0 && isOpen(order);

// The points an order holds, as the order shows them.
export const heldLabel = (order: OrderPoints) => (holdsNothing(order) ? 'No points held' : compact(order.points_held));

// The points that orders took, less refunds. Cancelled orders hold none.
export const pointsSpent = (orders: Order[]) =>
  orders.filter((order) => order.status !== 'cancelled').reduce((sum, order) => sum + order.points_held, 0);
