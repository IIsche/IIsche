import type { Product, ProductCategory } from '@/types';

export const CATALOG_CACHE_KEY = 'lispolis-shop-catalog-v1';

export interface CachedCatalog {
  products: Product[];
  savedAt: string;
}

const PRODUCT_CATEGORIES: ProductCategory[] = ['Смартфон', 'Ноутбук', 'Наушники', 'Электроника'];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isCachedProduct(value: unknown): value is Product {
  if (!isRecord(value)) return false;

  return typeof value.id === 'string'
    && typeof value.name === 'string'
    && typeof value.price === 'number'
    && Number.isFinite(value.price)
    && PRODUCT_CATEGORIES.includes(value.category as ProductCategory)
    && typeof value.image === 'string'
    && Array.isArray(value.risks)
    && value.risks.every((risk) => typeof risk === 'string')
    && typeof value.description === 'string'
    && (value.oldPrice === undefined || (typeof value.oldPrice === 'number' && Number.isFinite(value.oldPrice)))
    && (value.rating === undefined || (typeof value.rating === 'number' && Number.isFinite(value.rating)))
    && (value.badge === undefined || typeof value.badge === 'string');
}

export function readCatalogCache(): CachedCatalog | null {
  try {
    const raw = localStorage.getItem(CATALOG_CACHE_KEY);
    if (!raw) return null;

    const value: unknown = JSON.parse(raw);
    if (!isRecord(value) || typeof value.savedAt !== 'string' || !Number.isFinite(Date.parse(value.savedAt))) {
      return null;
    }
    if (!Array.isArray(value.products) || !value.products.every(isCachedProduct)) return null;

    return { products: value.products, savedAt: value.savedAt };
  } catch {
    // Storage may be disabled, full, or contain invalid JSON; use the demo catalog instead.
    return null;
  }
}

export function saveCatalogCache(products: Product[]): string {
  const savedAt = new Date().toISOString();
  try {
    localStorage.setItem(CATALOG_CACHE_KEY, JSON.stringify({ products, savedAt } satisfies CachedCatalog));
  } catch {
    // The live API remains the source of truth if browser storage is unavailable.
  }
  return savedAt;
}
