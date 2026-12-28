// The cart of one org's store, kept in the browser tab.
import { useEffect, useState } from 'react';
import { type CartLine, freshCart, type StoreProduct } from './shared';

// products is undefined until the store loads.
export function useCart(prefix: string, products: StoreProduct[] | undefined) {
  const [lines, setLines] = useState<CartLine[]>(() => loadCart(prefix));

  useEffect(() => saveCart(prefix, lines), [prefix, lines]);

  // the cart remembers products from before. meanwhile the price can change or the shirt can be sold out. so when
  // the store loads again, go through the cart and take the fresh data.
  useEffect(() => {
    if (products) setLines((current) => freshCart(current, products));
  }, [products]);

  const add = (product: StoreProduct) =>
    setLines((current) => (findLine(current, product.id) ? current : [...current, { product, quantity: 1 }]));

  // by is 1 or -1. A line stops at the stock and goes away at zero.
  const changeQuantity = (productId: number, by: number) =>
    setLines((current) =>
      current
        .map((line) => (line.product.id === productId ? { ...line, quantity: Math.min(line.quantity + by, line.product.stock) } : line))
        .filter((line) => line.quantity > 0),
    );

  return {
    lines,
    total: lines.reduce((sum, line) => sum + line.product.price * line.quantity, 0),
    has: (productId: number) => findLine(lines, productId) !== undefined,
    add,
    changeQuantity,
    clear: () => setLines([]),
  };
}

export type Cart = ReturnType<typeof useCart>;

const findLine = (lines: CartLine[], productId: number) => lines.find((line) => line.product.id === productId);

const storageKey = (prefix: string) => `cart_${prefix}`;

function loadCart(prefix: string): CartLine[] {
  try {
    return JSON.parse(sessionStorage.getItem(storageKey(prefix)) ?? '[]') as CartLine[];
  } catch {
    return [];
  }
}

function saveCart(prefix: string, lines: CartLine[]) {
  try {
    sessionStorage.setItem(storageKey(prefix), JSON.stringify(lines));
  } catch {
    // The cart stays in memory only.
  }
}
