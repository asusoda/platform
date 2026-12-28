// The Store page: the products members buy with points, and their orders.
import { Package, Plus, ShoppingBag } from 'lucide-react';
import { useMemo, useState } from 'react';
import { TabBar, useTabParam } from '../../components/tabs';
import { Button, Dialog, PageHeader, Stat, StatGrid } from '../../components/ui';
import { compact } from '../../lib/format';
import { useCurrentOrg } from '../../lib/org';
import type { Order, Product } from '../../lib/types';
import { isOpen, pointsSpent } from './held-points';
import { OrderDialog } from './order-form';
import { OrdersTab } from './orders';
import { ProductForm } from './product-form';
import { ProductsTab } from './products';
import { useOrders, useProducts } from './queries';

const TABS = [
  { id: 'products', label: 'Products' },
  { id: 'orders', label: 'Orders' },
] as const;

export function StorePage() {
  const { prefix } = useCurrentOrg();
  const [tab, setTab] = useTabParam(TABS);
  // The product in the form. product is null for a new one.
  const [editing, setEditing] = useState<{ product: Product | null } | null>(null);
  const [viewedOrder, setViewedOrder] = useState<Order | null>(null);
  const products = useProducts(prefix);
  const orders = useOrders(prefix);
  const productById = useMemo(() => new Map((products.data ?? []).map((product) => [product.id, product])), [products.data]);
  const openCount = (orders.data ?? []).filter(isOpen).length;
  const addProduct = () => setEditing({ product: null });
  return (
    <>
      <PageHeader
        action={
          <Button variant="primary" onClick={addProduct}>
            <Plus className="size-4" /> Add product
          </Button>
        }
      />
      <StoreStats products={products.data} orders={orders.data} openCount={openCount} />
      <TabBar
        label="Store"
        tabs={TABS}
        value={tab}
        onChange={setTab}
        extra={(id) =>
          id === 'orders' && openCount ? <span className="ml-1.5 text-xs text-muted tabular-nums">{openCount}</span> : null
        }
      />
      {tab === 'orders' ? (
        <OrdersTab orders={orders} onOpen={setViewedOrder} />
      ) : (
        <ProductsTab prefix={prefix} products={products} onEdit={(product) => setEditing({ product })} onAdd={addProduct} />
      )}
      <Dialog
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing?.product ? `Edit ${editing.product.name}` : 'Add product'}
        description="Prices are in points."
      >
        {editing ? (
          <ProductForm key={editing.product?.id ?? 'new'} prefix={prefix} product={editing.product} onDone={() => setEditing(null)} />
        ) : null}
      </Dialog>
      <OrderDialog prefix={prefix} order={viewedOrder} productById={productById} onClose={() => setViewedOrder(null)} />
    </>
  );
}

function StoreStats({ products, orders, openCount }: { products?: Product[]; orders?: Order[]; openCount: number }) {
  const soldOut = products?.filter((product) => product.stock <= 0).length;
  const inStock = products?.reduce((sum, product) => sum + Math.max(product.stock, 0), 0) ?? 0;
  return (
    <StatGrid className="mb-6">
      <Stat label="Products" value={products?.length ?? '-'} icon={<Package className="size-4" />} />
      <Stat label="Sold out" value={soldOut ?? '-'} sub={products ? `${compact(inStock)} items in stock` : undefined} />
      <Stat label="Open orders" value={orders ? openCount : '-'} sub="Not delivered yet" icon={<ShoppingBag className="size-4" />} />
      <Stat
        label="Points spent"
        value={orders ? compact(pointsSpent(orders)) : '-'}
        sub={orders ? `${orders.length} orders` : undefined}
      />
    </StatGrid>
  );
}
