import { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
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
    <div className="app-shell min-h-screen">
      <Header view={view} onNavigate={setView} />
      <main className="relative z-10 mx-auto max-w-7xl px-4 pb-10 pt-6 sm:px-6 sm:pt-8">
        {view === 'catalog' && <CatalogView />}
        {view === 'cart' && <CartView onGoCatalog={() => setView('catalog')} onGoPolicies={() => setView('policies')} />}
        {view === 'policies' && <PoliciesView onGoCatalog={() => setView('catalog')} />}
        {view === 'admin' && <AdminView />}
      </main>
      <footer className="site-footer relative z-10 border-t">
        <div className="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-5 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>ЛисПолис · демо-магазин электроники · выплаты не являются реальными</p>
          <p className="flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-sky-600" />
            По каждому вердикту — расчёт и цитата из правил
          </p>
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
