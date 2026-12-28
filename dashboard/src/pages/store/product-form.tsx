// Adds a product when product is null, else edits it.
import type { FormEvent } from 'react';
import { Button, Field, FormActions, Input, Textarea } from '../../components/ui';
import { useDraft } from '../../lib/draft';
import type { Product } from '../../lib/types';
import { type ProductRequest, useSaveProduct } from './queries';

type ProductDraft = { name: string; category: string; price: string; stock: string; image: string; description: string };

export function ProductForm({ prefix, product, onDone }: { prefix: string; product: Product | null; onDone: () => void }) {
  const { draft, set } = useDraft<ProductDraft>(() => toDraft(product));
  const save = useSaveProduct(prefix, product, onDone);
  // The create route refuses a price or stock of 0.
  const minStock = product ? 0 : 1;
  const request = buildProduct(draft);
  const isValid = Boolean(request.name) && request.price > 0 && Number.isInteger(request.stock) && request.stock >= minStock;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(request);
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Name">
          <Input value={draft.name} onChange={set('name')} placeholder="Club hoodie" maxLength={100} required autoFocus />
        </Field>
        <Field label="Category" hint="Optional. Groups products in the store.">
          <Input value={draft.category} onChange={set('category')} placeholder="Apparel" maxLength={50} />
        </Field>
        <Field label="Price (points)">
          <Input type="number" min={0} step="any" value={draft.price} onChange={set('price')} placeholder="250" required />
        </Field>
        <Field label="Stock" hint={product ? undefined : 'At least 1 for a new product.'}>
          <Input type="number" min={minStock} step={1} value={draft.stock} onChange={set('stock')} placeholder="20" required />
        </Field>
      </div>
      <Field label="Image URL" hint="Optional. A public https link to the product photo.">
        <Input type="url" value={draft.image} onChange={set('image')} placeholder="https://..." maxLength={255} />
      </Field>
      <Field label="Description">
        <Textarea value={draft.description} onChange={set('description')} className="min-h-20" />
      </Field>
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!isValid || save.isPending}>
          {product ? 'Save product' : 'Add product'}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

const toDraft = (product: Product | null): ProductDraft => ({
  name: product?.name ?? '',
  category: product?.category ?? '',
  price: product ? String(product.price) : '',
  stock: product ? String(product.stock) : '',
  image: product?.image_url ?? '',
  description: product?.description ?? '',
});

const buildProduct = (draft: ProductDraft): ProductRequest => ({
  name: draft.name.trim(),
  category: draft.category,
  price: Number(draft.price),
  stock: Number(draft.stock),
  image_url: draft.image.trim(),
  description: draft.description,
});
