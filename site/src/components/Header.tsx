
import { ShieldCheck, ShoppingCart, FileCheck2, Settings2, LayoutGrid } from 'lucide-react';
import type { View } from '@/types';
import { useCart } from '@/store';
import { cn } from './ui';

const NAV: Array<{ id: View; label: string; icon: typeof LayoutGrid }> = [
  { id: 'catalog', label: 'Каталог', icon: LayoutGrid },
  { id: 'cart', label: 'Корзина', icon: ShoppingCart },
  { id: 'policies', label: 'Мои полисы', icon: FileCheck2 },
  { id: 'admin', label: 'Админ-панель', icon: Settings2 },
];

export function Header({ view, onNavigate }: { view: View; onNavigate: (v: View) => void }) {
  const { count } = useCart();
  return (
    <header className="sticky top-0 z-40 border-b border-slate-100 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3 sm:px-6">
        <button onClick={() => onNavigate('catalog')} className="flex items-center gap-2.5 text-left">
          <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-600 text-white shadow-[0_8px_20px_rgba(5,150,105,0.3)]">
            <ShieldCheck className="h-5 w-5" />
          </span>
          <span className="leading-tight">
            <span className="block text-base font-extrabold tracking-tight text-slate-900">Страховка в один клик</span>
            <span className="block text-xs text-slate-500">магазин электроники + микрополис</span>
          </span>
        </button>

        <nav className="ml-auto flex items-center gap-1 overflow-x-auto">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = view === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                className={cn(
                  'relative flex shrink-0 items-center gap-2 rounded-full px-3.5 py-2 text-sm font-semibold transition-colors',
                  active ? 'bg-emerald-600 text-white' : 'text-slate-600 hover:bg-slate-100',
                )}
              >
                <Icon className="h-4 w-4" />
                <span className="hidden sm:inline">{item.label}</span>
                {item.id === 'cart' && count > 0 && (
                  <span
                    className={cn(
                      'flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[11px] font-bold',
                      active ? 'bg-white text-emerald-700' : 'bg-emerald-600 text-white',
                    )}
                  >
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
