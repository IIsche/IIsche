import { FileCheck2, LayoutGrid, Settings2, ShoppingCart } from 'lucide-react';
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
    <header className="site-header sticky top-0 z-40 border-b">
      <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-2.5 sm:px-6 sm:py-3">
        <button
          onClick={() => onNavigate('catalog')}
          className="flex min-w-0 shrink-0 items-center gap-2 text-left"
          aria-label="ЛисПолис — на главную"
        >
          <img src="/images/logo.png" alt="ЛисПолис" className="h-auto w-[126px] sm:w-[158px]" />
          <span className="hidden border-l border-slate-200 pl-3 text-[11px] font-semibold leading-tight text-slate-500 xl:block">
            магазин техники<br />с понятной защитой
          </span>
        </button>

        <nav aria-label="Основная навигация" className="ml-auto flex items-center gap-1 overflow-x-auto sm:gap-1.5">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = view === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                aria-current={active ? 'page' : undefined}
                aria-label={item.id === 'cart' && count > 0 ? `${item.label}, товаров: ${count}` : item.label}
                className={cn(
                  'relative flex h-10 shrink-0 items-center justify-center gap-2 rounded-full px-3 text-sm font-bold transition-all sm:px-3.5',
                  active
                    ? 'bg-[#FE8B2C] text-[#112353] shadow-[0_6px_16px_rgba(254,139,44,0.24)]'
                    : 'text-slate-600 hover:bg-[#E9EEFE] hover:text-[#112353]',
                )}
              >
                <Icon className="h-[17px] w-[17px]" />
                <span className="hidden sm:inline">{item.label}</span>
                {item.id === 'cart' && count > 0 && (
                  <span
                    className={cn(
                      'flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[11px] font-extrabold',
                      active ? 'bg-white/85 text-[#B95613]' : 'bg-[#3860BA] text-white',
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
