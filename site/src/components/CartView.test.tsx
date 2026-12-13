// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CartItem, Product } from '@/types';
import { useCart, useToast } from '@/store';
import { CartView } from './CartView';
import { createCart } from '@/api/shopApi';
import { saveCheckout } from '@/api/orderHistory';

vi.mock('@/store', () => ({
  useCart: vi.fn(),
  useToast: vi.fn(),
}));

vi.mock('@/api/shopApi', () => ({
  addCartItem: vi.fn(),
  checkout: vi.fn(),
  createCart: vi.fn(),
  createInsuranceOffer: vi.fn(),
  getApiErrorMessage: vi.fn(() => 'Shop API временно недоступен'),
  getOrder: vi.fn(),
  getPolicy: vi.fn(),
  ShopApiError: class ShopApiError extends Error {},
}));

vi.mock('@/api/orderHistory', () => ({
  saveCheckout: vi.fn(),
}));

vi.mock('./InsuranceWidget', () => ({

  InsuranceWidget: () => null,
}));

const useCartMock = vi.mocked(useCart);
const useToastMock = vi.mocked(useToast);

const PHONE: Product = {
  id: 'phone-1',
  name: 'Pixel 10',
  price: 64990,
  category: 'Смартфон',
  image: '/images/product-phone.svg',
  risks: ['Падение устройства'],
  description: 'Тестовый смартфон',
};

const ITEM: CartItem = {
  id: 'cart-item-1',
  product: PHONE,
  quantity: 1,
  unitPrice: 64990,
  lineTotal: 64990,
  hasInsurance: true,
};

function makeCartState(overrides: Partial<ReturnType<typeof useCart>> = {}) {
  return {
    products: [PHONE],
    catalogLoading: false,
    catalogError: null,
    catalogSource: 'api' as const,
    catalogSavedAt: null,
    refreshCatalog: vi.fn().mockResolvedValue(undefined),
    cartId: 'cart-1',
    cartLoading: false,
    cartError: null,
    items: [],
    add: vi.fn().mockResolvedValue(undefined),
    remove: vi.fn().mockResolvedValue(undefined),
    setQty: vi.fn().mockResolvedValue(undefined),
    toggleInsurance: vi.fn(),
    clear: vi.fn().mockResolvedValue(undefined),
    count: 0,
    ...overrides,
  } as ReturnType<typeof useCart>;
}

function setup(state: ReturnType<typeof useCart> = makeCartState()) {
  useCartMock.mockReturnValue(state);
  const push = vi.fn();
  useToastMock.mockReturnValue({ push } as ReturnType<typeof useToast>);
  const onGoCatalog = vi.fn();
  const onGoPolicies = vi.fn();
  render(<CartView onGoCatalog={onGoCatalog} onGoPolicies={onGoPolicies} />);
  return { onGoCatalog, onGoPolicies, push };
}

beforeEach(() => {
  vi.mocked(createCart).mockReset();
  vi.mocked(saveCheckout).mockReset();
});

afterEach(() => {
  cleanup();
});

describe('CartView', () => {
  it('shows a loading state while the remote cart is being restored', () => {
    setup(makeCartState({ cartLoading: true }));

    expect(screen.getByText(/Загружаем корзину/)).toBeInTheDocument();
  });

  it('offers navigation to the catalog when the cart is empty', () => {
    const { onGoCatalog } = setup();

    expect(screen.getByRole('heading', { name: 'Корзина пока отдыхает' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Перейти в каталог/ }));

    expect(onGoCatalog).toHaveBeenCalledOnce();
  });

  it('renders cart items and sends quantity/removal actions to the store', () => {
    const state = makeCartState({ items: [ITEM], count: 1 });
    setup(state);

    expect(screen.getByRole('heading', { name: 'Pixel 10' })).toBeInTheDocument();
    expect(screen.getByText('Товаров: 1')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Увеличить количество' }));
    expect(state.setQty).toHaveBeenCalledWith(PHONE.id, 2);

    fireEvent.click(screen.getByRole('button', { name: 'Удалить Pixel 10' }));
    expect(state.remove).toHaveBeenCalledWith(PHONE.id);
  });

  it('does not report a successful checkout when the Shop API is unavailable', async () => {
    vi.mocked(createCart).mockRejectedValueOnce(new Error('connection refused'));
    const { onGoPolicies, push } = setup(makeCartState({ items: [ITEM], count: 1 }));

    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    await waitFor(() => expect(push).toHaveBeenCalledWith(
      'Ошибка оформления',
      'Shop API временно недоступен',
    ));
    expect(onGoPolicies).not.toHaveBeenCalled();
    expect(saveCheckout).not.toHaveBeenCalled();
  });

  it('shows cart errors even when no items are available', () => {
    setup(makeCartState({ cartError: 'Корзина API недоступна' }));

    expect(screen.getByText('Корзина API недоступна')).toBeInTheDocument();
  });
});
