// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Product } from '@/types';
import { DEMO_PRODUCTS } from '@/data/demoProducts';
import { useCart, useToast } from '@/store';
import { CatalogView } from './CatalogView';

vi.mock('@/store', () => ({
  useCart: vi.fn(),
  useToast: vi.fn(),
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

const LAPTOP: Product = {
  id: 'laptop-1',
  name: 'ZenBook 14',
  price: 99990,
  category: 'Ноутбук',
  image: '/images/product-laptop.svg',
  risks: [],
  description: 'Тестовый ноутбук',
};

function makeCartState(overrides: Partial<ReturnType<typeof useCart>> = {}) {
  return {
    products: [],
    catalogLoading: false,
    catalogError: null,
    catalogSource: 'api' as const,
    catalogSavedAt: null,
    refreshCatalog: vi.fn().mockResolvedValue(undefined),
    cartId: null,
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
  useToastMock.mockReturnValue({ push: vi.fn() } as ReturnType<typeof useToast>);
  return render(<CatalogView />);
}

afterEach(() => {
  cleanup();
});

describe('CatalogView', () => {
  it('shows a loading state while the catalog is being requested', () => {
    setup(makeCartState({ catalogLoading: true }));

    expect(screen.getByText(/Загружаем каталог магазина/)).toBeInTheDocument();
  });

  it('renders products returned by the store and filters them by search text', () => {
    setup(makeCartState({ products: [PHONE, LAPTOP] }));

    expect(screen.getByRole('heading', { name: 'Pixel 10' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'ZenBook 14' })).toBeInTheDocument();

    fireEvent.change(screen.getByRole('textbox', { name: 'Поиск товаров' }), {
      target: { value: 'pixel' },
    });

    expect(screen.getByRole('heading', { name: 'Pixel 10' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'ZenBook 14' })).not.toBeInTheDocument();
  });

  it('keeps cached products visible and warns that they may be outdated', () => {
    setup(makeCartState({
      products: [PHONE],
      catalogSource: 'cache',
      catalogSavedAt: '2026-11-30T12:00:00.000Z',
      catalogError: 'Shop API временно недоступен',
    }));

    expect(screen.getByRole('heading', { name: 'Показан сохранённый каталог' })).toBeInTheDocument();
    expect(screen.getByText(/могут быть устаревшими/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Pixel 10' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Повторить запрос' })).toBeEnabled();
  });

  it('clearly labels demo products and disables adding them to the cart', () => {
    setup(makeCartState({
      products: DEMO_PRODUCTS,
      catalogSource: 'demo',
      catalogError: 'Shop API временно недоступен',
    }));

    expect(screen.getByRole('heading', { name: 'Shop API недоступен — показан демо-каталог' })).toBeInTheDocument();
    expect(screen.getByText(/цены условные/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Демо-смартфон' })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Только просмотр' }).every((button) => (button as HTMLButtonElement).disabled)).toBe(true);
  });

  it('shows the API error and lets the user retry loading the catalog', () => {
    const state = makeCartState({
      products: DEMO_PRODUCTS,
      catalogSource: 'demo',
      catalogError: 'Shop API недоступен',
    });
    setup(state);

    expect(screen.getByText('Shop API недоступен')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Повторить запрос' }));

    expect(state.refreshCatalog).toHaveBeenCalledOnce();
  });
});
