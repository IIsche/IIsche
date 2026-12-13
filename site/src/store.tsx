import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { CartItem, Product } from '@/types';
import { readCatalogCache, saveCatalogCache } from '@/data/catalogCache';
import { DEMO_PRODUCTS } from '@/data/demoProducts';
import {
  addCartItem,
  createCart,
  deleteCartItem,
  getApiErrorMessage,
  getCart,
  getProducts,
  mapProduct,
  ShopApiError,
  updateCartItem,
  type CartDto,
} from '@/api/shopApi';

const CART_ID_KEY = 'lispolis-shop-cart-id';

interface CartCtx {
  products: Product[];
  catalogLoading: boolean;
  catalogError: string | null;
  catalogSource: 'api' | 'cache' | 'demo' | null;
  catalogSavedAt: string | null;
  refreshCatalog: () => Promise<void>;
  cartId: string | null;
  cartLoading: boolean;
  cartError: string | null;
  items: CartItem[];
  add: (product: Product) => Promise<void>;
  remove: (productId: string) => Promise<void>;
  setQty: (productId: string, qty: number) => Promise<void>;
  toggleInsurance: (productId: string, value: boolean) => void;
  clear: () => Promise<void>;
  count: number;
}

const CartContext = createContext<CartCtx | null>(null);

function enqueue<T>(queue: { current: Promise<void> }, task: () => Promise<T>): Promise<T> {
  const result = queue.current.then(task, task);
  queue.current = result.then(() => undefined, () => undefined);
  return result;
}

function isExpiredCart(error: unknown): boolean {
  return error instanceof ShopApiError
    && ['CART_NOT_FOUND', 'CART_ALREADY_CHECKED_OUT'].includes(error.code);
}

export function CartProvider({ children }: { children: ReactNode }) {
  const [products, setProducts] = useState<Product[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [catalogSource, setCatalogSource] = useState<'api' | 'cache' | 'demo' | null>(null);
  const [catalogSavedAt, setCatalogSavedAt] = useState<string | null>(null);
  const [cartId, setCartId] = useState<string | null>(null);
  const [cartLoading, setCartLoading] = useState(true);
  const [cartError, setCartError] = useState<string | null>(null);
  const [items, setItems] = useState<CartItem[]>([]);
  const productsRef = useRef<Product[]>([]);
  const lastApiProductsRef = useRef<Product[] | null>(null);
  const lastApiCatalogSavedAtRef = useRef<string | null>(null);
  const cartIdRef = useRef<string | null>(null);
  const itemsRef = useRef<CartItem[]>([]);
  const insuranceSelectionRef = useRef<Record<string, boolean>>({});
  const mutationQueue = useRef<Promise<void>>(Promise.resolve());

  const applyCart = useCallback((cart: CartDto) => {
    const productsById = new Map(productsRef.current.map((product) => [product.id, product]));
    const nextItems = cart.items.flatMap((remoteItem) => {
      const product = productsById.get(remoteItem.product_id);
      if (!product) return [];
      return [{
        id: remoteItem.id,
        product,
        quantity: remoteItem.quantity,
        unitPrice: remoteItem.unit_price,
        lineTotal: remoteItem.line_total,
        hasInsurance: Boolean(insuranceSelectionRef.current[remoteItem.product_id]),
      }];
    });
    itemsRef.current = nextItems;
    setItems(nextItems);
  }, []);

  const resetCart = useCallback(() => {
    cartIdRef.current = null;
    setCartId(null);
    itemsRef.current = [];
    setItems([]);
    insuranceSelectionRef.current = {};
    try {
      localStorage.removeItem(CART_ID_KEY);
    } catch {
      // Ignore disabled browser storage.
    }
  }, []);

  const refreshCatalog = useCallback(async () => {
    setCatalogLoading(true);
    setCatalogError(null);
    setCartError(null);
    try {
      const result = await getProducts();
      const mappedProducts = result.items.map(mapProduct);
      productsRef.current = mappedProducts;
      lastApiProductsRef.current = mappedProducts;
      lastApiCatalogSavedAtRef.current = saveCatalogCache(mappedProducts);
      setProducts(mappedProducts);
      setCatalogSource('api');
      setCatalogSavedAt(null);
    } catch (error) {
      const cachedCatalog = readCatalogCache();
      const fallbackProducts = cachedCatalog?.products ?? lastApiProductsRef.current ?? DEMO_PRODUCTS;
      productsRef.current = fallbackProducts;
      setProducts(fallbackProducts);
      setCatalogSource(cachedCatalog || lastApiProductsRef.current ? 'cache' : 'demo');
      setCatalogSavedAt(cachedCatalog?.savedAt ?? lastApiCatalogSavedAtRef.current);
      setCatalogError(getApiErrorMessage(error));
      setCatalogLoading(false);
      setCartLoading(false);
      return;
    }

    let savedCartId = cartIdRef.current;
    if (!savedCartId) {
      try {
        savedCartId = localStorage.getItem(CART_ID_KEY);
      } catch {
        savedCartId = null;
      }
    }

    if (!savedCartId) {
      cartIdRef.current = null;
      setCartId(null);
      itemsRef.current = [];
      setItems([]);
      setCartLoading(false);
      setCatalogLoading(false);
      return;
    }

    setCartLoading(true);
    cartIdRef.current = savedCartId;
    setCartId(savedCartId);
    try {
      const cart = await getCart(savedCartId);
      applyCart(cart);
    } catch (error) {
      if (error instanceof ShopApiError && error.code === 'CART_NOT_FOUND') {
        resetCart();
      } else {
        setCartError(getApiErrorMessage(error));
      }
    } finally {
      setCartLoading(false);
      setCatalogLoading(false);
    }
  }, [applyCart, resetCart]);

  useEffect(() => {
    // Restore the product catalogue and the server-owned cart on startup.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refreshCatalog();
  }, [refreshCatalog]);

  const ensureCart = useCallback(async () => {
    if (cartIdRef.current) return cartIdRef.current;
    const cart = await createCart();
    cartIdRef.current = cart.id;
    setCartId(cart.id);
    setCartError(null);
    try {
      localStorage.setItem(CART_ID_KEY, cart.id);
    } catch {
      // The current session can still use the cart if storage is disabled.
    }
    applyCart(cart);
    return cart.id;
  }, [applyCart]);

  const add = useCallback((product: Product) => enqueue(mutationQueue, async () => {
    let id = await ensureCart();
    try {
      const cart = await addCartItem(id, product.id, 1);
      applyCart(cart);
      setCartError(null);
    } catch (error) {
      if (!isExpiredCart(error)) throw error;
      resetCart();
      id = await ensureCart();
      const cart = await addCartItem(id, product.id, 1);
      applyCart(cart);
      setCartError(null);
    }
  }), [applyCart, ensureCart, resetCart]);

  const remove = useCallback((productId: string) => enqueue(mutationQueue, async () => {
    const id = cartIdRef.current;
    const item = itemsRef.current.find((row) => row.product.id === productId);
    if (!id || !item) return;
    const cart = await deleteCartItem(id, item.id);
    delete insuranceSelectionRef.current[productId];
    applyCart(cart);
    setCartError(null);
  }), [applyCart]);

  const setQty = useCallback((productId: string, qty: number) => enqueue(mutationQueue, async () => {
    const id = cartIdRef.current;
    const item = itemsRef.current.find((row) => row.product.id === productId);
    if (!id || !item) return;
    const cart = qty <= 0
      ? await deleteCartItem(id, item.id)
      : await updateCartItem(id, item.id, qty);
    if (qty <= 0) delete insuranceSelectionRef.current[productId];
    applyCart(cart);
    setCartError(null);
  }), [applyCart]);

  const toggleInsurance = useCallback((productId: string, value: boolean) => {
    insuranceSelectionRef.current[productId] = value;
    const nextItems = itemsRef.current.map((item) =>
      item.product.id === productId ? { ...item, hasInsurance: value } : item,
    );
    itemsRef.current = nextItems;
    setItems(nextItems);
  }, []);

  const clear = useCallback(() => enqueue(mutationQueue, async () => {
    const id = cartIdRef.current;
    if (!id) return;
    const productIds = itemsRef.current.map((item) => item.product.id);
    for (const productId of productIds) {
      const item = itemsRef.current.find((row) => row.product.id === productId);
      if (!item) continue;
      const cart = await deleteCartItem(id, item.id);
      delete insuranceSelectionRef.current[productId];
      applyCart(cart);
    }
    setCartError(null);
  }), [applyCart]);

  const count = useMemo(() => items.reduce((sum, item) => sum + item.quantity, 0), [items]);

  const value = useMemo(
    () => ({
      products,
      catalogLoading,
      catalogError,
      catalogSource,
      catalogSavedAt,
      refreshCatalog,
      cartId,
      cartLoading,
      cartError,
      items,
      add,
      remove,
      setQty,
      toggleInsurance,
      clear,
      count,
    }),
    [
      products,
      catalogLoading,
      catalogError,
      catalogSource,
      catalogSavedAt,
      refreshCatalog,
      cartId,
      cartLoading,
      cartError,
      items,
      add,
      remove,
      setQty,
      toggleInsurance,
      clear,
      count,
    ],
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

// Context hooks are exported alongside their providers by design.
// eslint-disable-next-line react-refresh/only-export-components
export function useCart() {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used inside CartProvider');
  return ctx;
}

interface Toast {
  id: number;
  title: string;
  text?: string;
}

const ToastContext = createContext<{ push: (title: string, text?: string) => void } | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const push = useCallback((title: string, text?: string) => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev.slice(-2), { id, title, text }]);
    setTimeout(() => setToasts((prev) => prev.filter((toast) => toast.id !== id)), 4200);
  }, []);

  return (
    <ToastContext.Provider value={{ push }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(92vw,360px)] flex-col gap-2">
        {toasts.map((toast) => (
          <div key={toast.id} className="pointer-events-auto rounded-2xl bg-slate-900 px-4 py-3 text-white shadow-2xl">
            <p className="text-sm font-bold">{toast.title}</p>
            {toast.text && <p className="mt-0.5 text-xs text-slate-300">{toast.text}</p>}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// Context hooks are exported alongside their providers by design.
// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside ToastProvider');
  return ctx;
}
