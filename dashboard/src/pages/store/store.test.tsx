// @vitest-environment jsdom
import { cleanup, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { Order, Product } from '../../lib/types';
import { BASE, moduleOff, openApp, requests, serve, stubBrowser } from '../../test/app';

const product = (overrides: Partial<Product>): Product => ({
  id: 1,
  name: 'Sticker',
  description: 'Logo sticker',
  price: 5,
  stock: 100,
  image_url: null,
  category: 'Stickers',
  organization_id: 1,
  created_at: null,
  updated_at: null,
  ...overrides,
});

const order: Order = {
  id: 7,
  user_id: 1,
  total_amount: 10,
  status: 'pending',
  message: null,
  created_at: '2026-11-28T10:00:00Z',
  updated_at: null,
  organization_id: 1,
  user_name: 'Alice',
  user_email: 'alice@asu.edu',
  items: [{ id: 1, product_id: 1, quantity: 2, price_at_time: 5 }],
  points_held: 10,
};

const store = {
  ...BASE,
  '/api/storefront/soda/products': [product({}), product({ id: 2, name: 'Hoodie', price: 300, stock: 0, category: null })],
  '/api/storefront/soda/orders': [order],
};

beforeEach(() => {
  tokens.set('test-token');
  stubBrowser();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokens.clear();
});

describe('store page', () => {
  it('lists the products with their stock', async () => {
    serve(store);
    openApp('/soda/store');
    expect(await screen.findByText('Sticker')).toBeTruthy();
    expect(screen.getByText('sold out')).toBeTruthy();
    expect(screen.getByText('No category')).toBeTruthy();
  });

  it('lists the orders on the Orders tab', async () => {
    const user = userEvent.setup();
    serve(store);
    openApp('/soda/store');
    await user.click(await screen.findByRole('tab', { name: /Orders/ }));
    expect(await screen.findByText('#7')).toBeTruthy();
    expect(screen.getByText('Alice')).toBeTruthy();
  });

  it('deletes a product after the question', async () => {
    const user = userEvent.setup();
    serve({ ...store, 'DELETE /api/storefront/soda/products/2': { message: 'deleted' } });
    openApp('/soda/store');
    await user.click(await screen.findByRole('button', { name: 'Delete Hoodie' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(dialog.textContent).toContain('Members can no longer buy it');
    expect(requests).not.toContain('DELETE /api/storefront/soda/products/2');
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }));
    await vi.waitFor(() => expect(requests).toContain('DELETE /api/storefront/soda/products/2'));
  });

  it('says when the store is empty', async () => {
    serve({ ...BASE, '/api/storefront/soda/products': [], '/api/storefront/soda/orders': [] });
    openApp('/soda/store');
    expect(await screen.findByText('No products yet')).toBeTruthy();
  });

  it('shows the error when the products do not load', async () => {
    serve(BASE);
    openApp('/soda/store');
    expect((await screen.findAllByText('not found')).length).toBeGreaterThan(0);
  });

  it('says the sub-module is off', async () => {
    serve({ ...BASE, ...moduleOff('points.store') });
    openApp('/soda/store');
    expect(await screen.findByText('Store is off')).toBeTruthy();
  });
});
