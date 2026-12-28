// The products a member can put in the cart.
import type { UseQueryResult } from '@tanstack/react-query';
import { Package } from 'lucide-react';
import { Button, Card, CardHeader, EmptyState, ListBody } from '../../components/ui';
import { compact } from '../../lib/format';
import type { StoreBody, StoreProduct } from './shared';
import type { Cart } from './use-cart';

export function ProductsCard({ store, cart, onAdd }: { store: UseQueryResult<StoreBody>; cart: Cart; onAdd: (product: StoreProduct) => void }) {
  const products = store.data?.products ?? [];
  return (
    <Card>
      <CardHeader title="Products" hint="Prices are in points." />
      <ListBody
        error={store.error}
        loading={store.isLoading}
        isEmpty={!products.length}
        empty={
          <EmptyState icon={Package} title="No products yet">
            Officers add products on the dashboard.
          </EmptyState>
        }
      >
        <ul className="grid gap-3 p-3 sm:grid-cols-2">
          {products.map((product) => (
            <ProductTile key={product.id} product={product} isInCart={cart.has(product.id)} onAdd={() => onAdd(product)} />
          ))}
        </ul>
      </ListBody>
    </Card>
  );
}

function ProductTile({ product, isInCart, onAdd }: { product: StoreProduct; isInCart: boolean; onAdd: () => void }) {
  return (
    <li className="flex flex-col overflow-hidden rounded-xl border border-line bg-bg">
      <ProductImage url={product.image_url} />
      <div className="flex flex-1 flex-col gap-1 p-3">
        <div className="flex items-start justify-between gap-2">
          <span className="font-medium">{product.name}</span>
          <span className="text-sm font-medium tabular-nums">{compact(product.price)}</span>
        </div>
        {product.description ? <p className="text-xs text-pretty text-muted">{product.description}</p> : null}
        <div className="mt-auto flex items-center justify-between pt-2">
          <span className="text-xs text-muted">{product.stock} left</span>
          <Button onClick={onAdd} disabled={isInCart}>
            {isInCart ? 'In cart' : 'Add to cart'}
          </Button>
        </div>
      </div>
    </li>
  );
}

function ProductImage({ url }: { url: string | null }) {
  if (url) return <img src={url} alt="" className="aspect-[16/9] w-full object-cover sm:aspect-[4/3]" loading="lazy" />;
  return (
    <div className="flex aspect-[16/9] items-center sm:aspect-[4/3] justify-center bg-panel-2 text-muted">
      <Package className="size-8" />
    </div>
  );
}
