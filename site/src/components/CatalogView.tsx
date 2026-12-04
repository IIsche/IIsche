

import { useMemo, useState } from 'react';
import { Search, ShieldCheck, Zap, FileText } from 'lucide-react';
import { PRODUCTS } from '@/data';
import { ProductCard } from './ProductCard';
import { Badge, Card, Input } from './ui';
import { cn } from './ui';

const CATEGORIES = ['Все', 'Смартфон', 'Ноутбук', 'Наушники'] as const;

export function CatalogView() {
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>('Все');
  const [query, setQuery] = useState('');

  const filtered = useMemo(() => {
    return PRODUCTS.filter((p) => {
      const byCat = category === 'Все' || p.category === category;
      const byQuery = p.name.toLowerCase().includes(query.trim().toLowerCase());
      return byCat && byQuery;
    });
  }, [category, query]);

  return (
    <div className="space-y-6">
      {/* Hero */}
      <Card className="overflow-hidden border-emerald-100 bg-gradient-to-br from-emerald-700 via-emerald-600 to-teal-600 text-white">
        <div className="grid gap-6 p-6 sm:p-10 md:grid-cols-[1.4fr_1fr] md:items-center">
          <div>
            <Badge tone="amber" className="bg-white/20 text-white">
              <Zap className="h-3 w-3" /> Микрополис за 30 секунд
            </Badge>
            <h1 className="mt-4 text-3xl font-extrabold leading-tight tracking-tight sm:text-4xl">
              Страховка в один клик — прямо в корзине
            </h1>
            <p className="mt-3 max-w-xl text-sm leading-relaxed text-emerald-50 sm:text-base">
              Умный ассистент честно объяснит за 3 предложения: что покрывает полис, что — нет, и сколько это стоит.
              Без мелкого шрифта и звёздочек.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1.5 text-xs font-semibold">
                <ShieldCheck className="h-3.5 w-3.5" /> Выплата до 50 000 ₽
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1.5 text-xs font-semibold">
                <FileText className="h-3.5 w-3.5" /> Цитата из правил в вердикте
              </span>
            </div>
          </div>
          <div className="hidden rounded-3xl bg-white/10 p-5 backdrop-blur md:block">
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-100">Как это работает</p>
            <ol className="mt-3 space-y-2.5 text-sm">
              {['Добавьте технику в корзину', 'Спросите ассистента: «Почему это выгодно?»', 'Оформите полис в один клик', 'При событии — вердикт с цитатой и суммой'].map(
                (step, i) => (
                  <li key={step} className="flex gap-2.5">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-white text-xs font-bold text-emerald-700">
                      {i + 1}
                    </span>
                    <span className="text-emerald-50">{step}</span>
                  </li>
                ),
              )}
            </ol>
          </div>
        </div>
      </Card>

      {/* Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Поиск: смартфон, ноутбук, наушники…"
            className="pl-10"
          />
        </div>
        <div className="flex gap-1.5 overflow-x-auto">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              onClick={() => setCategory(c)}
              className={cn(
                'shrink-0 rounded-full px-4 py-2 text-sm font-semibold transition-colors',
                category === c ? 'bg-slate-900 text-white' : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-50',
              )}
            >
              {c}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <Card className="px-6 py-12 text-center">
          <p className="font-bold text-slate-900">Ничего не нашлось</p>
          <p className="mt-1 text-sm text-slate-500">Попробуйте другой запрос или категорию.</p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((p) => (
            <ProductCard key={p.id} product={p} />
          ))}
        </div>
      )}
    </div>
  );
}
