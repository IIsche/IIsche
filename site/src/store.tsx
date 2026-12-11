
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import type { CartItem, Product } from '@/types';
import { PRODUCTS } from '@/data';

interface CartCtx {
  items: CartItem[];
  add: (product: Product) => void;
  remove: (productId: string) => void;
  setQty: (productId: string, qty: number) => void;
  toggleInsurance: (productId: string, value: boolean) => void;
  clear: () => void;
  count: number;
}

const CartContext = createContext<CartCtx | null>(null);

export function CartProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<CartItem[]>([]);

  useEffect(() => {
    try {
      const raw = localStorage.getItem('strahovka-cart');
      if (raw) {
        const parsed = JSON.parse(raw) as Array<{ productId: string; quantity: number; hasInsurance: boolean }>;
        const restored: CartItem[] = parsed
          .map((row) => {
            const product = PRODUCTS.find((p) => p.id === row.productId);
            return product ? { product, quantity: row.quantity, hasInsurance: row.hasInsurance } : null;
          })
          .filter((x): x is CartItem => x !== null);
        // Restore browser state after the initial render.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setItems(restored);
      }
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(
        'strahovka-cart',
        JSON.stringify(items.map((i) => ({ productId: i.product.id, quantity: i.quantity, hasInsurance: i.hasInsurance }))),
      );
    } catch {
      /* ignore */
    }
  }, [items]);

  const add = useCallback((product: Product) => {
    setItems((prev) => {
      const found = prev.find((i) => i.product.id === product.id);
      if (found) return prev.map((i) => (i.product.id === product.id ? { ...i, quantity: i.quantity + 1 } : i));
      return [...prev, { product, quantity: 1, hasInsurance: false }];
    });
  }, []);

  const remove = useCallback((productId: string) => {
    setItems((prev) => prev.filter((i) => i.product.id !== productId));
  }, []);

  const setQty = useCallback((productId: string, qty: number) => {
    setItems((prev) =>
      qty <= 0
        ? prev.filter((i) => i.product.id !== productId)
        : prev.map((i) => (i.product.id === productId ? { ...i, quantity: qty } : i)),
    );
  }, []);

  const toggleInsurance = useCallback((productId: string, value: boolean) => {
    setItems((prev) => prev.map((i) => (i.product.id === productId ? { ...i, hasInsurance: value } : i)));
  }, []);

  const clear = useCallback(() => setItems([]), []);

  const count = useMemo(() => items.reduce((s, i) => s + i.quantity, 0), [items]);

  const value = useMemo(
    () => ({ items, add, remove, setQty, toggleInsurance, clear, count }),
    [items, add, remove, setQty, toggleInsurance, clear, count],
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
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 4200);
  }, []);

  return (
    <ToastContext.Provider value={{ push }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(92vw,360px)] flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} className="pointer-events-auto rounded-2xl bg-slate-900 px-4 py-3 text-white shadow-2xl">
            <p className="text-sm font-bold">{t.title}</p>
            {t.text && <p className="mt-0.5 text-xs text-slate-300">{t.text}</p>}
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
