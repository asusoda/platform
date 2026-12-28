// One order: its items, and the status and message that the officer changes.
import { Trash2 } from 'lucide-react';
import type { FormEvent } from 'react';
import { Button, Dialog, Field, FormActions, Select, Table, Td, Textarea, Th, Tr, useConfirm } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import { compact, when } from '../../lib/format';
import type { Order, Product } from '../../lib/types';
import { heldLabel } from './held-points';
import { useOrderChange } from './queries';

// The statuses update_order_status accepts. A checkout order starts as completed, which officers cannot set.
const STATUSES = ['pending', 'processing', 'shipped', 'delivered', 'cancelled'];

// Statuses with nothing left for an officer to do.
const CLOSED_STATUSES = new Set(['delivered', 'cancelled']);

export function OrderDialog({
  prefix,
  order,
  productById,
  onClose,
}: {
  prefix: string;
  order: Order | null;
  productById: Map<number, Product>;
  onClose: () => void;
}) {
  return (
    <Dialog
      open={Boolean(order)}
      onClose={onClose}
      title={order ? `Order #${order.id}` : 'Order'}
      description={order ? placedText(order) : undefined}
      wide
    >
      {order ? <OrderForm key={order.id} prefix={prefix} order={order} productById={productById} onDone={onClose} /> : null}
    </Dialog>
  );
}

function OrderForm({
  prefix,
  order,
  productById,
  onDone,
}: {
  prefix: string;
  order: Order;
  productById: Map<number, Product>;
  onDone: () => void;
}) {
  const confirm = useConfirm();
  const saved = { status: order.status, message: order.message ?? '' };
  const { draft, set } = useDraft(saved);
  const { save, remove } = useOrderChange(prefix, order, onDone);
  const isStatusChanged = draft.status !== saved.status;
  const isChanged = isStatusChanged || draft.message !== saved.message;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    // The route refuses a status it does not know, so the status goes only when it changed.
    save.mutate(isStatusChanged ? draft : { message: draft.message });
  };
  const askToDelete = async () => {
    if (await confirm(`Delete order #${order.id}? ${deleteEffect(order)}`, 'Delete')) remove.mutate();
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <OrderItems order={order} productById={productById} />
      <div className="grid gap-5 sm:grid-cols-[200px_minmax(0,1fr)]">
        <Field label="Status">
          <Select value={draft.status} onChange={set('status')}>
            {statusOptions(order).map((status) => (
              <option key={status} value={status} disabled={!STATUSES.includes(status)}>
                {status}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Message to the member" hint="For example, where and when to pick up the order.">
          <Textarea value={draft.message} onChange={set('message')} className="min-h-20" />
        </Field>
      </div>
      <FormActions error={save.error ?? remove.error}>
        <Button variant="primary" disabled={!isChanged || save.isPending}>
          Save order
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button type="button" variant="danger" className="ml-auto" disabled={remove.isPending} onClick={() => void askToDelete()}>
          <Trash2 className="size-4" /> Delete
        </Button>
      </FormActions>
    </form>
  );
}

function OrderItems({ order, productById }: { order: Order; productById: Map<number, Product> }) {
  return (
    <div className="overflow-hidden rounded-lg border border-line">
      <Table>
        <thead>
          <tr>
            <Th>Item</Th>
            <Th className="text-right">Qty</Th>
            <Th className="text-right">Points</Th>
          </tr>
        </thead>
        <tbody>
          {order.items.map((item) => (
            <Tr key={item.id}>
              <Td className="w-full max-w-0">
                <div className="truncate">{productById.get(item.product_id)?.name ?? `Product ${item.product_id} (deleted)`}</div>
                <div className="text-xs text-muted tabular-nums">{compact(item.price_at_time)} each</div>
              </Td>
              <Td className="text-right tabular-nums">{item.quantity}</Td>
              <Td className="text-right tabular-nums">{compact(item.price_at_time * item.quantity)}</Td>
            </Tr>
          ))}
          <Tr>
            <Td className="font-medium">Total</Td>
            <Td />
            <Td className="text-right font-medium tabular-nums">{compact(order.total_amount)}</Td>
          </Tr>
          <Tr>
            <Td className="text-muted">Points held</Td>
            <Td />
            <Td className="text-right text-muted tabular-nums">{heldLabel(order)}</Td>
          </Tr>
        </tbody>
      </Table>
    </div>
  );
}

// the status of this order may be one we cant set ourselves, like "completed". but the dropdown still has to show
// it, so put it in front of the list.
const statusOptions = (order: Order) => (STATUSES.includes(order.status) ? STATUSES : [order.status, ...STATUSES]);

const placedText = (order: Order) =>
  `${[order.user_name, order.user_email].filter(Boolean).join(', ')}. Placed ${when(order.created_at)}.`;

// What a delete does to the stock and to the member's points.
function deleteEffect(order: Order): string {
  if (CLOSED_STATUSES.has(order.status)) return 'Stock and points do not change.';
  if (order.points_held <= 0) return 'Its items go back into stock.';
  return `Its items go back into stock and the member gets ${compact(order.points_held)} points back.`;
}
