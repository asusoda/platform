// The cart card: the lines, the total and the button that places the order.
import { Minus, Plus, ShoppingCart } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Button, Card, CardHeader, ErrorNote, OkNote } from '../../components/ui';
import { compact } from '../../lib/format';
import { type CartLine, storePath } from './shared';
import type { Cart } from './use-cart';

type Order = {
  error: unknown;
  canPlace: boolean;
  place: () => void;
  // The points the last order holds, null when there is no order to report
  heldPoints: number | null;
};

export function CartCard({
  prefix,
  cart,
  order,
  isSignedIn,
  pointsLeft,
}: {
  prefix: string;
  cart: Cart;
  order: Order;
  isSignedIn: boolean;
  pointsLeft?: number;
}) {
  return (
    <Card>
      <CardHeader title="Cart" />
      <div className="space-y-3 p-4">
        {cart.lines.length ? (
          <>
            <ul className="space-y-2">
              {cart.lines.map((line) => (
                <CartRow key={line.product.id} line={line} onChange={(by) => cart.changeQuantity(line.product.id, by)} />
              ))}
            </ul>
            <div className="flex justify-between border-t border-line pt-3 text-sm font-medium">
              <span>Total</span>
              <span className="tabular-nums">{compact(cart.total)} points</span>
            </div>
            {order.error ? <ErrorNote error={order.error} /> : null}
            {isSignedIn ? (
              <Button variant="primary" className="w-full" onClick={order.place} disabled={!order.canPlace}>
                Place order
              </Button>
            ) : (
              <SignInToOrder prefix={prefix} />
            )}
          </>
        ) : (
          <p className="flex items-center gap-2 text-sm text-muted">
            <ShoppingCart className="size-4" /> The cart is empty.
          </p>
        )}
        {order.heldPoints !== null ? <OrderPlaced heldPoints={order.heldPoints} pointsLeft={pointsLeft} /> : null}
      </div>
    </Card>
  );
}

function CartRow({ line, onChange }: { line: CartLine; onChange: (by: 1 | -1) => void }) {
  return (
    <li className="flex items-center gap-2 text-sm">
      <span className="min-w-0 flex-1 truncate">{line.product.name}</span>
      <StepButton label={`One less ${line.product.name}`} onClick={() => onChange(-1)}>
        <Minus className="size-3.5" />
      </StepButton>
      <span className="w-5 text-center tabular-nums">{line.quantity}</span>
      <StepButton label={`One more ${line.product.name}`} onClick={() => onChange(1)}>
        <Plus className="size-3.5" />
      </StepButton>
    </li>
  );
}

function StepButton({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <Button variant="ghost" size="icon" aria-label={label} onClick={onClick}>
      {children}
    </Button>
  );
}

function SignInToOrder({ prefix }: { prefix: string }) {
  return (
    <p className="text-xs text-muted">
      <Link to={`${storePath(prefix)}/login`} className="underline">
        Sign in
      </Link>{' '}
      to place the order.
    </p>
  );
}

function OrderPlaced({ heldPoints, pointsLeft }: { heldPoints: number; pointsLeft?: number }) {
  return (
    <OkNote>
      Order placed. {compact(heldPoints)} points are held for it
      {pointsLeft === undefined ? '' : `, and you have ${compact(pointsLeft)} left`}. An officer will get it to you.
    </OkNote>
  );
}
