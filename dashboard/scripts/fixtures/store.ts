// The store: its products, and the orders that members placed.
import { ORG } from './org.ts';
import { memberId, PEOPLE } from './points.ts';
import { type At, DAY, HOUR } from './time.ts';

type OrderItem = [product: number, quantity: number];

export function storeRoutes(at: At) {
  return {
    [`/api/storefront/${ORG.prefix}/products` as const]: buildProducts(at),
    [`/api/storefront/${ORG.prefix}/orders` as const]: buildOrders(at),
  };
}

function buildProducts(at: At) {
  const product = (id: number, name: string, category: string, price: number, stock: number, updated: number) => ({
    id,
    name,
    description: null,
    price,
    stock,
    image_url: null,
    category,
    organization_id: ORG.id,
    created_at: at(-90 * DAY),
    updated_at: at(updated),
  });
  return [
    product(1, 'Club hoodie', 'Apparel', 250, 14, -3 * DAY),
    product(2, 'Rover sticker submodule', 'Stickers', 20, 120, -12 * DAY),
    product(3, 'Arduino starter kit', 'Hardware', 180, 0, -1 * DAY),
    product(4, 'Competition T-shirt', 'Apparel', 120, 32, -20 * DAY),
    product(5, 'Servo motor', 'Hardware', 40, 25, -6 * DAY),
  ];
}

function buildOrders(at: At) {
  const products = buildProducts(at);
  // The id of a product is its place in the list, from 1.
  const totalOf = (items: OrderItem[]) =>
    items.reduce((sum, [productId, quantity]) => sum + products[productId - 1].price * quantity, 0);
  const order = (
    id: number,
    place: number,
    status: string,
    offset: number,
    items: OrderItem[],
    message: string | null = null,
  ) => ({
    id,
    user_id: memberId(place),
    total_amount: totalOf(items),
    status,
    message,
    created_at: at(offset),
    updated_at: at(offset + HOUR),
    organization_id: ORG.id,
    user_name: PEOPLE[place][0],
    user_email: PEOPLE[place][1],
    items: items.map(([productId, quantity], index) => ({
      id: id * 10 + index,
      product_id: productId,
      quantity,
      price_at_time: products[productId - 1].price,
    })),
    // A cancelled order gave its points back. Order 42 was placed before member orders held points.
    points_held: status === 'cancelled' || id === 42 ? 0 : totalOf(items),
  });
  return [
    order(44, 2, 'pending', -3 * HOUR, [
      [1, 1],
      [2, 2],
    ]),
    order(43, 5, 'processing', -1 * DAY, [[5, 2]], 'Pick up at the Thursday build night.'),
    order(42, 7, 'pending', -2 * DAY, [[4, 1]]),
    order(41, 0, 'delivered', -5 * DAY, [[2, 2]], 'Picked up.'),
    order(40, 1, 'cancelled', -11 * DAY, [[3, 1]]),
  ];
}
