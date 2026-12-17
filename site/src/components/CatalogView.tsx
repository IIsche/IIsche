import { useMemo, useState } from 'react';
import { ArrowDown, Check, Loader2, Search, ShieldCheck, Sparkles, Zap } from 'lucide-react';
import { ProductCard } from './ProductCard';
import { Badge, Button, Card, EmptyState, Input } from './ui';
import { cn } from './ui';
import { useCart } from '@/store';
import { formatIsoDateTime } from '@/data/dates';

const CATEGORIES = ['Все', 'Смартфон', 'Ноутбук', 'Наушники', 'Электроника'] as const;

export function CatalogView() {
  const {
    products,
    catalogLoading,
    catalogError,
    catalogSource,
    catalogSavedAt,
    refreshCatalog,
  } = useCart();
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>('Все');
  const [query, setQuery] = useState('');
  const [reduceMotion] = useState(
    () =>
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  );

  const filtered = useMemo(() => {
    return products.filter((product) => {
      const byCat = category === 'Все' || product.category === category;
      const byQuery = product.name.toLowerCase().includes(query.trim().toLowerCase());
      return byCat && byQuery;
    });
  }, [products, category, query]);

  function scrollToCatalog() {
    document.getElementById('catalog-grid')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  return (
    <div className="space-y-8">
      <Card className="catalog-hero relative overflow-hidden rounded-[32px] border">
        <div className="pointer-events-none absolute -left-16 top-24 h-48 w-48 rounded-full bg-white/60 blur-2xl" />
        <div className="relative z-10 grid gap-2 px-5 py-7 sm:px-9 sm:py-9 md:grid-cols-[1.08fr_0.92fr] md:items-center lg:px-12 lg:py-10">
          <div className="relative z-20 max-w-2xl">
            <Badge tone="amber" className="gap-1.5 bg-[#FFEAD8] px-3 py-1.5 text-[#9D5217]">
              <Zap className="h-3.5 w-3.5 fill-current" />
              Микрополис за 30 секунд
            </Badge>
            <h1 className="mt-4 max-w-[650px] text-[32px] font-extrabold leading-[1.08] tracking-tight text-[#112353] sm:text-[42px] lg:text-[48px]">
              Техника, которую любите. Защита, которая рядом.
            </h1>
            <p className="mt-4 max-w-xl text-sm font-medium leading-relaxed text-slate-600 sm:text-base">
              ЛисПолис помогает выбрать смартфон, ноутбук или наушники и добавить к покупке понятную защиту — без мелкого шрифта и сложных условий.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <Button size="lg" onClick={scrollToCatalog}>
                Смотреть каталог <ArrowDown className="h-4 w-4" />
              </Button>
              <span className="inline-flex items-center gap-2 text-sm font-bold text-[#3860BA]">
                <ShieldCheck className="h-[18px] w-[18px]" />
                Защита на 12 месяцев
              </span>
            </div>
            <div className="mt-6 flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-2 rounded-full border border-white/90 bg-white/75 px-3 py-2 text-xs font-bold text-slate-700 shadow-sm">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#E9EEFE] text-[#3860BA]"><Check className="h-3 w-3" /></span>
                Выплата до 50 000 ₽
              </span>
              <span className="inline-flex items-center gap-2 rounded-full border border-white/90 bg-white/75 px-3 py-2 text-xs font-bold text-slate-700 shadow-sm">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#FFEAD8] text-[#B95613]"><Sparkles className="h-3 w-3" /></span>
                Ассистент объяснит условия
              </span>
            </div>
          </div>

          <div className="relative mx-auto mt-2 flex h-[225px] w-full max-w-[440px] items-end justify-center sm:h-[265px] md:mt-0 md:h-[310px] lg:h-[350px]">
            <div className="hero-orbit absolute inset-x-4 bottom-2 top-8 rounded-[46%]" />
            <div className="absolute right-2 top-3 z-20 flex items-center gap-2 rounded-2xl border border-white/80 bg-white/90 px-3 py-2 shadow-[0_12px_30px_rgba(17,35,83,0.12)] sm:right-0 sm:px-4 sm:py-3">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E9EEFE] text-[#3860BA]">
                <ShieldCheck className="h-5 w-5" />
              </span>
              <span>
                <span className="block text-[11px] font-bold uppercase tracking-wide text-slate-400">Под защитой</span>
                <span className="block text-sm font-extrabold text-[#112353]">каждый день</span>
              </span>
            </div>
            {reduceMotion ? (
              <img
                src="/images/fox-peek.png"
                alt="Лисёнок ЛисПолис выглядывает из-за карточки"
                className="hero-fox relative z-10 max-h-full w-[88%] max-w-[370px] object-contain object-bottom"
                fetchPriority="high"
              />
            ) : (
              <video
                className="hero-fox hero-fox-video relative z-10 max-h-full w-[88%] max-w-[370px] object-contain object-bottom"
                autoPlay
                muted
                playsInline
                preload="auto"
                poster="/images/fox-peek-poster.jpg"
                role="img"
                aria-label="Лисёнок ЛисПолис выглядывает из-за карточки"
              >
                <source src="/images/fox-peek.webm" type="video/webm" />
                <source src="/images/fox-peek.mp4" type="video/mp4" />
              </video>
            )}
            <div className="absolute bottom-3 left-1 z-20 rounded-2xl border border-white/80 bg-white/90 px-3 py-2 shadow-[0_12px_30px_rgba(17,35,83,0.1)] sm:left-0 sm:px-4">
              <p className="text-[10px] font-extrabold uppercase tracking-[0.14em] text-slate-400">Премия</p>
              <p className="text-sm font-extrabold text-[#112353]">по предложению магазина</p>
            </div>
          </div>
        </div>
      </Card>

      <section id="catalog-grid" className="scroll-mt-28 space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs font-extrabold uppercase tracking-[0.16em] text-[#3860BA]">Выберите своё</p>
            <h2 className="mt-1 text-2xl font-extrabold tracking-tight text-slate-900 sm:text-[28px]">Популярная техника</h2>
            <p className="mt-1 text-sm font-medium text-slate-500">Добавьте товар в корзину — защита будет рядом.</p>
          </div>
          <Badge tone="blue" className="px-3 py-1.5">{filtered.length} товаров</Badge>
        </div>

        <div className="flex flex-col gap-3 rounded-[24px] border border-slate-100 bg-white/75 p-3 shadow-[0_8px_24px_rgba(17,35,83,0.04)] sm:flex-row sm:items-center sm:p-3.5">
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute left-4 top-1/2 h-[17px] w-[17px] -translate-y-1/2 text-slate-400" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Поиск по каталогу…"
              className="border-transparent bg-[#F7F9FF] pl-11 shadow-none focus:bg-white"
              aria-label="Поиск товаров"
            />
          </div>
          <div className="flex gap-1.5 overflow-x-auto pb-0.5 sm:max-w-full">
            {CATEGORIES.map((c) => (
              <button
                key={c}
                onClick={() => setCategory(c)}
                aria-pressed={category === c}
                className={cn(
                  'shrink-0 rounded-full px-4 py-2.5 text-sm font-bold transition-all',
                  category === c
                    ? 'bg-[#112353] text-white shadow-[0_5px_12px_rgba(17,35,83,0.16)]'
                    : 'border border-slate-200 bg-white text-slate-600 hover:border-[#B9CCFB] hover:bg-[#F5F7FF] hover:text-[#112353]',
                )}
              >
                {c}
              </button>
            ))}
          </div>
        </div>

        {catalogLoading && products.length === 0 ? (
          <Card className="flex items-center justify-center gap-2 px-6 py-16 text-sm font-semibold text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin text-[#6595FE]" /> Загружаем каталог магазина…
          </Card>
        ) : (
          <div className="space-y-4">
            {catalogSource === 'cache' && (
              <Card className="flex flex-col items-start gap-3 border-amber-200 bg-amber-50 p-5 sm:p-6">
                <div>
                  <h3 className="font-extrabold text-amber-950">Показан сохранённый каталог</h3>
                  <p className="mt-1 text-sm font-medium text-amber-900">
                    Последние успешно загруженные товары. Данные и цены могут быть устаревшими.
                  </p>
                  {catalogSavedAt && (
                    <p className="mt-1 text-xs font-medium text-amber-800">
                      Последнее успешное обновление: {formatIsoDateTime(catalogSavedAt)}
                    </p>
                  )}
                  {catalogError && <p role="alert" className="mt-2 text-sm font-semibold text-amber-950">{catalogError}</p>}
                  {catalogLoading && <p role="status" className="mt-2 text-sm font-semibold text-amber-900">Повторно проверяем Shop API…</p>}
                </div>
                <Button variant="secondary" onClick={() => void refreshCatalog()} disabled={catalogLoading}>
                  {catalogLoading ? 'Проверяем…' : 'Повторить запрос'}
                </Button>
              </Card>
            )}

            {catalogSource === 'demo' && (
              <Card className="flex flex-col items-start gap-3 border-amber-200 bg-amber-50 p-5 sm:p-6">
                <div>
                  <h3 className="font-extrabold text-amber-950">Shop API недоступен — показан демо-каталог</h3>
                  <p className="mt-1 text-sm font-medium text-amber-900">
                    Товары и цены условные. Добавление в корзину и оформление недоступны в демо-режиме.
                  </p>
                  {catalogError && <p role="alert" className="mt-2 text-sm font-semibold text-amber-950">{catalogError}</p>}
                  {catalogLoading && <p role="status" className="mt-2 text-sm font-semibold text-amber-900">Повторно проверяем Shop API…</p>}
                </div>
                <Button variant="secondary" onClick={() => void refreshCatalog()} disabled={catalogLoading}>
                  {catalogLoading ? 'Проверяем…' : 'Повторить запрос'}
                </Button>
              </Card>
            )}

            {catalogLoading && products.length > 0 && catalogSource === 'api' && (
              <p role="status" className="text-sm font-semibold text-slate-500">Обновляем каталог магазина…</p>
            )}

            {filtered.length === 0 ? (
              <EmptyState
                eyebrow="Ничего не найдено"
                title="Лисёнок не нашёл такой товар"
                text="Попробуйте изменить запрос или выбрать другую категорию."
                image="/images/fox-sad.png"
                imageAlt="Лисёнок грустит и ищет товар"
              />
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {filtered.map((product) => (
                  <ProductCard key={product.id} product={product} canAddToCart={catalogSource !== 'demo'} />
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
