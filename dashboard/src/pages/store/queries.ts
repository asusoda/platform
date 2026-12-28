// The products and orders of the org store, and the changes an officer makes to them.
import { type QueryClient, queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { Order, Product } from '../../lib/types';
import { POINTS_REFETCH_MS, refreshPoints } from '../points/queries';

const storePath = (prefix: string) => `/api/storefront/${prefix}`;

const productsQuery = (prefix: string) =>
  queryOptions({
    queryKey: ['store', prefix, 'products'],
    queryFn: () => api<Product[]>(`${storePath(prefix)}/products`),
    enabled: Boolean(prefix),
  });

const ordersQuery = (prefix: string) =>
  queryOptions({
    queryKey: ['store', prefix, 'orders'],
    queryFn: () => api<Order[]>(`${storePath(prefix)}/orders`),
    enabled: Boolean(prefix),
    // Member orders arrive from the member store, so the list asks again
    refetchInterval: POINTS_REFETCH_MS,
  });

export const useProducts = (prefix: string) => useQuery(productsQuery(prefix));
export const useOrders = (prefix: string) => useQuery(ordersQuery(prefix));

// Starts both Store requests, for a sidebar hover or before the module check of the page answers.
export function prefetchStore(client: QueryClient, prefix: string) {
  void client.prefetchQuery(productsQuery(prefix));
  void client.prefetchQuery(ordersQuery(prefix));
}

export type ProductRequest = {
  name: string;
  category: string;
  price: number;
  stock: number;
  image_url: string;
  description: string;
};

// product is null for a new one.
export function useSaveProduct(prefix: string, product: Product | null, onSaved: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (request: ProductRequest) =>
      product
        ? send(`${storePath(prefix)}/products/${product.id}`, 'PUT', request)
        : send(`${storePath(prefix)}/products`, 'POST', request),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['store', prefix] });
      onSaved();
    },
  });
}

export function useDeleteProduct(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (product: Product) => send(`${storePath(prefix)}/products/${product.id}`, 'DELETE'),
    onSuccess: () => client.invalidateQueries({ queryKey: ['store', prefix] }),
  });
}

// Saves or deletes one order. Both can give points back, so every page with a points total loads again.
export function useOrderChange(prefix: string, order: Order, onDone: () => void) {
  const client = useQueryClient();
  const path = `${storePath(prefix)}/orders/${order.id}`;
  const onSuccess = () => {
    refreshPoints(client, prefix);
    onDone();
  };
  const save = useMutation({
    mutationFn: (changes: { status?: string; message: string }) => send(path, 'PUT', changes),
    onSuccess,
  });
  const remove = useMutation({ mutationFn: () => send(path, 'DELETE'), onSuccess });
  return { save, remove };
}
