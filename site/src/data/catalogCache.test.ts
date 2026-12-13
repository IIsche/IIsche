import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Product } from '@/types';
import { CATALOG_CACHE_KEY, readCatalogCache, saveCatalogCache } from './catalogCache';

const PRODUCTS: Product[] = [{
  id: 'phone-1',
  name: 'Pixel 10',
  price: 64990,
  category: 'Смартфон',
  image: '/images/product-phone.svg',
  risks: ['Падение устройства'],
  description: 'Тестовый смартфон',
}];

function createStorage(): Storage {
  const values = new Map<string, string>();
  return {
    get length() {
      return values.size;
    },
    clear() {
      values.clear();
    },
    getItem(key: string) {
      return values.get(String(key)) ?? null;
    },
    key(index: number) {
      return Array.from(values.keys())[index] ?? null;
    },
    removeItem(key: string) {
      values.delete(String(key));
    },
    setItem(key: string, value: string) {
      values.set(String(key), String(value));
    },
  } as Storage;
}

let storage: Storage;

beforeEach(() => {
  storage = createStorage();
  vi.stubGlobal('localStorage', storage);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('catalog cache', () => {
  it('persists a successfully loaded product list with its save timestamp', () => {
    saveCatalogCache(PRODUCTS);

    const cached = readCatalogCache();
    expect(cached?.products).toEqual(PRODUCTS);
    expect(cached?.savedAt).toBeTruthy();
    expect(Number.isNaN(Date.parse(cached?.savedAt || ''))).toBe(false);
    expect(JSON.parse(storage.getItem(CATALOG_CACHE_KEY) || 'null').products).toEqual(PRODUCTS);
  });

  it('returns null when there is no cache or the saved JSON is corrupt', () => {
    expect(readCatalogCache()).toBeNull();
    storage.setItem(CATALOG_CACHE_KEY, '{not-json');
    expect(readCatalogCache()).toBeNull();
  });

  it('rejects invalid timestamps and malformed product entries', () => {
    storage.setItem(CATALOG_CACHE_KEY, JSON.stringify({ products: PRODUCTS, savedAt: 'not-a-date' }));
    expect(readCatalogCache()).toBeNull();

    storage.setItem(CATALOG_CACHE_KEY, JSON.stringify({
      products: [{ ...PRODUCTS[0], price: 'free' }],
      savedAt: new Date().toISOString(),
    }));
    expect(readCatalogCache()).toBeNull();
  });

  it('handles disabled browser storage without crashing', () => {
    vi.stubGlobal('localStorage', {
      getItem: () => { throw new Error('storage disabled'); },
      setItem: () => { throw new Error('storage disabled'); },
    });

    expect(readCatalogCache()).toBeNull();
    expect(() => saveCatalogCache(PRODUCTS)).not.toThrow();
  });
});
