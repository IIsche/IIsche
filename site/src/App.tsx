

import { useState } from 'react';
import type { View } from '@/types';
import { CartProvider, ToastProvider } from '@/store';
import { Header } from '@/components/Header';
import { CatalogView } from '@/components/CatalogView';
import { CartView } from '@/components/CartView';
import { PoliciesView } from '@/components/PoliciesView';
import { AdminView } from '@/components/AdminView';

function Shop() {
  const [view, setView] = useState<View>('catalog');

  return (
    <div className="min-h-screen">
      <Header view={view} onNavigate={setView} />
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
        {view === 'catalog' && <CatalogView />}
        {view === 'cart' && <CartView onGoCatalog={() => setView('catalog')} onGoPolicies={() => setView('policies')} />}
        {view === 'policies' && <PoliciesView onGoCatalog={() => setView('catalog')} />}
        {view === 'admin' && <AdminView />}
      </main>
      <footer className="border-t border-slate-200/70 bg-white/60">
        <div className="mx-auto flex max-w-7xl flex-col gap-1 px-4 py-5 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>Страховка в один клик · MVP для хакатона · Демо-данные, выплаты не являются реальными</p>
          <p>Правила: п. 2.1–2.4 покрываются · п. 3.4–3.6 исключены</p>
        </div>
      </footer>
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <CartProvider>
        <Shop />
      </CartProvider>
    </ToastProvider>
  );
}
