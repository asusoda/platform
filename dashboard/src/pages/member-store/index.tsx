// The org store for members: products for everyone, and the cart, points and orders after sign-in.
import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { AuthFrame } from '../../components/auth-frame';
import { ErrorAbove, TextButton } from '../../components/ui';
import { compact } from '../../lib/format';
import { CartCard } from './cart';
import { OrdersCard } from './orders';
import { ProductsCard } from './products';
import { type MemberProfile, type StoreBody, type StoreProduct, storePath } from './shared';
import { useCart } from './use-cart';
import { useMemberOrders, useMemberProfile, usePlaceOrder, useSignOut, useStore } from './use-store';

export function MemberStorePage() {
  const prefix = useParams().prefix ?? '';
  const signInError = useSearchParams()[0].get('error');
  const store = useStore(prefix);
  const orders = useMemberOrders(prefix);
  const isSignedIn = orders.isSuccess;
  const profile = useMemberProfile(prefix, isSignedIn);
  const signOut = useSignOut();
  const cart = useCart(prefix, store.data?.products);
  // The points the last order holds, shown until the member adds to the cart again
  const [heldPoints, setHeldPoints] = useState<number | null>(null);
  const placeOrder = usePlaceOrder(prefix, (placed) => {
    cart.clear();
    setHeldPoints(placed.points_held);
  });

  const addToCart = (product: StoreProduct) => {
    setHeldPoints(null);
    cart.add(product);
  };

  return (
    <AuthFrame width="max-w-5xl">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <StoreTitle organization={store.data?.organization} />
        {isSignedIn ? (
          <SignedInMember profile={profile.data} onSignOut={() => signOut.mutate()} isSigningOut={signOut.isPending} />
        ) : (
          <Link
            to={`${storePath(prefix)}/login`}
            className="flex h-9 items-center rounded-lg bg-fg px-3 text-sm font-medium text-bg hover:opacity-90"
          >
            Member sign-in
          </Link>
        )}
      </div>
      <ErrorAbove error={signOut.error ?? signInError} />
      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <ProductsCard store={store} cart={cart} onAdd={addToCart} />
        <div className="space-y-6">
          <CartCard
            prefix={prefix}
            cart={cart}
            order={{
              error: placeOrder.error,
              canPlace: !placeOrder.isPending && Boolean(store.data) && !store.isError,
              place: () => placeOrder.mutate(cart),
              heldPoints,
            }}
            isSignedIn={isSignedIn}
            pointsLeft={profile.data?.current_organization.points}
          />
          {isSignedIn ? <OrdersCard orders={orders.data} /> : null}
        </div>
      </div>
    </AuthFrame>
  );
}

function StoreTitle({ organization }: { organization?: StoreBody['organization'] }) {
  return (
    <div className="min-w-0">
      <h1 className="text-2xl font-semibold tracking-tight">{organization?.name ?? 'Store'}</h1>
      <p className="mt-1 text-sm text-pretty text-muted">{organization?.description ?? 'Spend the points you earn at events.'}</p>
    </div>
  );
}

function SignedInMember({ profile, onSignOut, isSigningOut }: { profile?: MemberProfile; onSignOut: () => void; isSigningOut: boolean }) {
  return (
    <div className="text-right text-sm">
      <div className="font-medium">{profile?.user.name ?? profile?.user.email ?? 'Signed in'}</div>
      <div className="text-muted tabular-nums">{profile ? `${compact(profile.current_organization.points)} points` : ''}</div>
      <TextButton onClick={onSignOut} disabled={isSigningOut}>
        Sign out
      </TextButton>
    </div>
  );
}
