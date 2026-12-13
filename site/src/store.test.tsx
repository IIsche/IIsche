// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { CATALOG_CACHE_KEY, readCatalogCache } from '@/data/catalogCache';
import { CartProvider, useCart } from './store';
import { getProducts, ShopApiError, type ProductDto } from '@/api/shopApi';

vi.mock('@/api/shopApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/shopApi')>();
  return { ...actual, getProducts: vi.fn() };
});

const getProductsMock = vi.mocked(getProducts);

const LIVE_PRODUCT: ProductDto = {
  id: 'live-phone-1',
  name: 'Pixel 10 from API',
  category: 'smartphone',
  price: 64990,
};

function CatalogProbe() {
  const { products, catalogLoading, catalogError, catalogSource, catalogSavedAt, refreshCatalog } = useCart();
  return (
    <div>
      <span data-testid="catalog-loading">{String(catalogLoading)}</span>
      <span data-testid="catalog-source">{catalogSource || 'none'}</span>
      <span data-testid="catalog-error">{catalogError || ''}</span>
      <span data-testid="catalog-saved-at">{catalogSavedAt || ''}</span>
      <ul data-testid="catalog-products">
        {products.map((product) => <li key={product.id}>{product.name}</li>)}
      </ul>
      <button onClick={() => void refreshCatalog()}>Повторить каталог</button>
    </div>
  );
}

function renderProvider() {
  return render(
    <CartProvider>
      <CatalogProbe />
    </CartProvider>,
  );
}

function networkError() {
  return new ShopApiError('Connection refused', 0, 'NETWORK_ERROR');
}

beforeEach(() => {
  localStorage.clear();
  getProductsMock.mockReset();
  getProductsMock.mockResolvedValue({ items: [LIVE_PRODUCT] });
});

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe('CartProvider catalog fallback', () => {
  it('saves a successful API catalog for a later offline visit', async () => {
    renderProvider();

    await waitFor(() => expect(screen.getByTestId('catalog-source')).toHaveTextContent('api'));
    expect(screen.getByText('Pixel 10 from API')).toBeInTheDocument();
    expect(readCatalogCache()?.products).toMatchObject([{ id: 'live-phone-1', name: 'Pixel 10 from API' }]);
  });

  it('uses the cached API catalog and timestamp when the API is unavailable', async () => {
    const cachedProducts = [{
      id: 'cached-phone',
      name: 'Cached Pixel',
      price: 50000,
      category: 'Смартфон' as const,
      image: '/images/product-phone.svg',
      risks: [],
      description: 'Previously loaded from the API',
    }];
    const savedAt = '2026-11-30T12:00:00.000Z';
    localStorage.setItem(CATALOG_CACHE_KEY, JSON.stringify({ products: cachedProducts, savedAt }));
    getProductsMock.mockRejectedValueOnce(networkError());

    renderProvider();

    await waitFor(() => expect(screen.getByTestId('catalog-source')).toHaveTextContent('cache'));
    expect(screen.getByText('Cached Pixel')).toBeInTheDocument();
    expect(screen.getByTestId('catalog-saved-at')).toHaveTextContent(savedAt);
    expect(screen.getByTestId('catalog-error')).toHaveTextContent('Shop API');
  });

  it('keeps the last API catalog in memory if storage becomes unavailable', async () => {
    renderProvider();

    await waitFor(() => expect(screen.getByTestId('catalog-source')).toHaveTextContent('api'));
    const browserStorage = localStorage;
    vi.stubGlobal('localStorage', {
      getItem: () => { throw new Error('storage disabled'); },
      setItem: () => { throw new Error('storage disabled'); },
      removeItem: () => { throw new Error('storage disabled'); },
    });
    getProductsMock.mockRejectedValueOnce(networkError());
    fireEvent.click(screen.getByRole('button', { name: 'Повторить каталог' }));

    await waitFor(() => expect(screen.getByTestId('catalog-source')).toHaveTextContent('cache'));
    expect(screen.getByText('Pixel 10 from API')).toBeInTheDocument();
    vi.stubGlobal('localStorage', browserStorage);
  });

  it('uses demo products, and does not cache them, if no API catalog has ever been saved', async () => {
    getProductsMock.mockRejectedValueOnce(networkError());

    renderProvider();

    await waitFor(() => expect(screen.getByTestId('catalog-source')).toHaveTextContent('demo'));
    expect(screen.getByText('Демо-смартфон')).toBeInTheDocument();
    expect(screen.getByTestId('catalog-error')).toHaveTextContent('Shop API');
    expect(localStorage.getItem('lispolis-shop-catalog-v1')).toBeNull();
  });

  it('keeps a retry action and replaces demo data with real API data after recovery', async () => {
    getProductsMock.mockRejectedValueOnce(networkError());
    renderProvider();

    await waitFor(() => expect(screen.getByTestId('catalog-source')).toHaveTextContent('demo'));
    getProductsMock.mockResolvedValueOnce({ items: [LIVE_PRODUCT] });
    fireEvent.click(screen.getByRole('button', { name: 'Повторить каталог' }));

    await waitFor(() => expect(screen.getByTestId('catalog-source')).toHaveTextContent('api'));
    expect(screen.getByText('Pixel 10 from API')).toBeInTheDocument();
    expect(screen.getByTestId('catalog-error')).toBeEmptyDOMElement();
    expect(localStorage.getItem('lispolis-shop-catalog-v1')).not.toBeNull();
  });
});
