// The products of the store, by name.
import type { UseQueryResult } from '@tanstack/react-query';
import { ImageOff, Package, Pencil, Plus } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, CardHeader, DeleteButton, EmptyState, ErrorNote, ListBody, Table, Td, Th, Tr } from '../../components/ui';
import { compact, timeAgo } from '../../lib/format';
import type { Product } from '../../lib/types';
import { useDeleteProduct } from './queries';

export function ProductsTab({
  prefix,
  products,
  onEdit,
  onAdd,
}: {
  prefix: string;
  products: UseQueryResult<Product[]>;
  onEdit: (product: Product) => void;
  onAdd: () => void;
}) {
  const remove = useDeleteProduct(prefix);
  const sorted = [...(products.data ?? [])].sort((first, second) => first.name.localeCompare(second.name));
  return (
    <Card>
      <CardHeader title="Products" />
      {remove.error ? (
        <div className="border-b border-line p-4">
          <ErrorNote error={remove.error} />
        </div>
      ) : null}
      <ListBody error={products.error} loading={products.isLoading} rows={5} isEmpty={!sorted.length} empty={<NoProducts onAdd={onAdd} />}>
        <Table>
          <thead>
            <tr>
              <Th>Product</Th>
              <Th className="text-right">Price</Th>
              <Th className="text-right">Stock</Th>
              <Th className="hidden text-right md:table-cell">Updated</Th>
              <Th>
                <span className="sr-only">Actions</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((product) => (
              <ProductRow
                key={product.id}
                product={product}
                isDeleting={remove.isPending}
                onEdit={() => onEdit(product)}
                onDelete={() => remove.mutate(product)}
              />
            ))}
          </tbody>
        </Table>
      </ListBody>
    </Card>
  );
}

function NoProducts({ onAdd }: { onAdd: () => void }) {
  return (
    <EmptyState
      icon={Package}
      title="No products yet"
      action={
        <Button variant="primary" onClick={onAdd}>
          <Plus className="size-4" /> Add product
        </Button>
      }
    >
      Members buy products with points.
    </EmptyState>
  );
}

function ProductRow({
  product,
  isDeleting,
  onEdit,
  onDelete,
}: {
  product: Product;
  isDeleting: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <Tr>
      <Td className="w-full max-w-0">
        <div className="flex min-w-0 items-center gap-3">
          <Thumbnail url={product.image_url} name={product.name} />
          <div className="min-w-0">
            <div className="truncate font-medium">{product.name}</div>
            <div className="truncate text-xs text-muted">{product.category ?? 'No category'}</div>
          </div>
        </div>
      </Td>
      <Td className="text-right whitespace-nowrap tabular-nums">{compact(product.price)}</Td>
      <Td className="text-right">
        {product.stock > 0 ? <span className="tabular-nums">{product.stock}</span> : <Badge tone="warn">sold out</Badge>}
      </Td>
      <Td className="hidden text-right text-xs whitespace-nowrap text-muted md:table-cell">{timeAgo(product.updated_at)}</Td>
      <Td className="pr-2 pl-0">
        <div className="flex items-center justify-end">
          <Button variant="ghost" size="icon" title="Edit" aria-label={`Edit ${product.name}`} onClick={onEdit}>
            <Pencil className="size-4" />
          </Button>
          <DeleteButton
            label={`Delete ${product.name}`}
            question={`Delete ${product.name}? Members can no longer buy it.`}
            onDelete={onDelete}
            disabled={isDeleting}
          />
        </div>
      </Td>
    </Tr>
  );
}

// The product photo, or a grey icon when there is no photo or it does not load.
function Thumbnail({ url, name }: { url: string | null; name: string }) {
  const [isBroken, setIsBroken] = useState(false);
  return (
    <span className="flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-md border border-line bg-panel-2 text-muted">
      {url && !isBroken ? (
        <img src={url} alt={name} className="size-full object-cover" onError={() => setIsBroken(true)} />
      ) : (
        <ImageOff className="size-4" aria-hidden />
      )}
    </span>
  );
}
