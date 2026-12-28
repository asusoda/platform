// The requests of the member store: the products, the member's points and orders, a new order and sign-out.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { POINTS_REFETCH_MS } from '../points/queries';
import { type CartLine, type MemberOrder, type MemberProfile, memberApi, type PlacedOrder, type StoreBody } from './shared';

export function useStore(prefix: string) {
  return useQuery({
    queryKey: ['member-store', prefix, 'store'],
    // The members route needs the sign-in, and a visitor gets the public one.
    queryFn: () =>
      memberApi<StoreBody>(`/api/storefront/${prefix}/members/store`).catch(() =>
        memberApi<StoreBody>(`/api/storefront/${prefix}/store`),
      ),
  });
}

// It fails without a sign-in, so its success also says that the member is signed in.
export function useMemberOrders(prefix: string) {
  return useQuery({
    queryKey: ['member-store', prefix, 'orders'],
    queryFn: () => memberApi<MemberOrder[]>(`/api/storefront/${prefix}/members/orders`),
    retry: false,
  });
}

export function useMemberProfile(prefix: string, isSignedIn: boolean) {
  return useQuery({
    queryKey: ['member-store', prefix, 'profile'],
    queryFn: () => memberApi<MemberProfile>(`/api/points/${prefix}/member_profile`),
    enabled: isSignedIn,
    retry: false,
    // Points that officers add show without a reload
    refetchInterval: POINTS_REFETCH_MS,
  });
}

// Ends the API session, which holds the Discord sign-in.
export function useSignOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => memberApi('/api/auth/logout', { method: 'POST', body: '{}' }),
    // The cache holds the stores of every org that this browser opened, so all of them are cleared
    onSuccess: () => client.resetQueries({ queryKey: ['member-store'] }),
  });
}

export function usePlaceOrder(prefix: string, onPlaced: (placed: PlacedOrder) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (cart: { lines: CartLine[]; total: number }) =>
      memberApi<PlacedOrder>(`/api/storefront/${prefix}/members/orders`, {
        method: 'POST',
        body: JSON.stringify({ total_amount: cart.total, items: cart.lines.map(toOrderItem) }),
      }),
    onSuccess: (placed) => {
      onPlaced(placed);
      void client.invalidateQueries({ queryKey: ['member-store', prefix] });
    },
  });
}

const toOrderItem = (line: CartLine) => ({ product_id: line.product.id, quantity: line.quantity, price: line.product.price });
