import { useMemo, useState } from 'react';
import { ArrowRight, Loader2, Minus, Plus, ShieldCheck, ShoppingCart, Trash2 } from 'lucide-react';
import { formatMoney, insurancePriceFor } from '@/data';
import { useCart, useToast } from '@/store';
import { Button, Card, EmptyState } from './ui';
import { InsuranceWidget } from './InsuranceWidget';

export function CartView({ onGoCatalog, onGoPolicies }: { onGoCatalog: () => void; onGoPolicies: () => void }) {
  const { items, remove, setQty, toggleInsurance, clear } = useCart();
  const { push } = useToast();
  const [buyingId, setBuyingId] = useState<string | null>(null);
  const [buyingAll, setBuyingAll] = useState(false);

  const totals = useMemo(() => {
    const goods = items.reduce((sum, item) => sum + item.product.price * item.quantity, 0);
    const insurance = items
      .filter((item) => item.hasInsurance)
      .reduce((sum, item) => sum + insurancePriceFor(item.product.price) * item.quantity, 0);
    return { goods, insurance, total: goods + insurance };
  }, [items]);

  const insuredCount = items.filter((item) => item.hasInsurance).length;

  async function createPolicy(item: (typeof items)[number]) {
    await new Promise((resolve) => setTimeout(resolve, 500));

    const newPolicy = {
      id: crypto.randomUUID(),
      productId: item.product.id,
      productName: item.product.name,
      productPrice: item.product.price,
      insurancePrice: insurancePriceFor(item.product.price),
      quantity: item.quantity,
      status: 'active',
      createdAt: new Date().toISOString(),
    };

    const existing = JSON.parse(localStorage.getItem('strahovka-policies') || '[]');
    localStorage.setItem('strahovka-policies', JSON.stringify([...existing, newPolicy]));
    return newPolicy;
  }

  async function buyOne(item: (typeof items)[number]) {
    setBuyingId(item.product.id);
    try {
      await createPolicy(item);
      remove(item.product.id);
      push('Полис оформлен', `${item.product.name} — защита активна 12 месяцев.`);
      onGoPolicies();
    } catch {
      push('Ошибка оформления', 'Попробуйте ещё раз через минуту.');
    } finally {
      setBuyingId(null);
    }
  }

  async function buyAll() {
    const insured = items.filter((item) => item.hasInsurance);
    if (insured.length === 0) {
      push('Нет полисов к оформлению', 'Отметьте «Защитить покупку» хотя бы у одного товара.');
      return;
    }
    setBuyingAll(true);
    try {
      for (const item of insured) await createPolicy(item);
      insured.forEach((item) => remove(item.product.id));
      push('Полисы оформлены', `Оформлено полисов: ${insured.length}.`);
      onGoPolicies();
    } catch {
      push('Ошибка оформления', 'Часть полисов могла не оформиться. Проверьте «Мои полисы».');
    } finally {
      setBuyingAll(false);
    }
  }

  if (items.length === 0) {
    return (
      <EmptyState
        eyebrow="Корзина"
        title="Корзина пока отдыхает"
        text="Добавьте смартфон, ноутбук или наушники из каталога — а ЛисПолис предложит подходящую защиту прямо здесь."
        image="/images/fox-sleep.png"
        imageAlt="Лисёнок сладко спит, пока корзина пустая"
        action={
          <Button onClick={onGoCatalog}>
            <ShoppingCart className="h-4 w-4" /> Перейти в каталог
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.16em] text-[#3860BA]">Ваш заказ</p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-slate-900 sm:text-[30px]">Корзина</h1>
          <p className="mt-1 text-sm font-medium text-slate-500">Проверьте товары и добавьте защиту, если она вам нужна.</p>
        </div>
        <span className="rounded-full bg-[#E9EEFE] px-3.5 py-2 text-sm font-extrabold text-[#3860BA]">
          Товаров: {items.reduce((sum, item) => sum + item.quantity, 0)}
        </span>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <div className="space-y-4">
          {items.map((item) => (
            <Card key={item.product.id} className="p-4 sm:p-5">
              <div className="flex gap-4">
                <img
                  src={item.product.image}
                  alt={item.product.name}
                  className="h-24 w-24 shrink-0 rounded-2xl bg-[#F5F7FF] object-cover sm:h-28 sm:w-28"
                  loading="lazy"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-xs font-extrabold uppercase tracking-wide text-slate-400">{item.product.category}</p>
                      <h2 className="mt-0.5 text-base font-extrabold leading-snug text-slate-900">{item.product.name}</h2>
                      <p className="mt-1 text-sm font-medium text-slate-500">{formatMoney(item.product.price)} за единицу</p>
                    </div>
                    <button
                      onClick={() => remove(item.product.id)}
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-slate-400 transition-colors hover:bg-red-50 hover:text-red-600"
                      aria-label={`Удалить ${item.product.name}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <div className="flex items-center gap-1 rounded-full border border-slate-200 bg-white p-1">
                      <button
                        onClick={() => setQty(item.product.id, item.quantity - 1)}
                        className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 transition-colors hover:bg-[#E9EEFE] hover:text-[#112353]"
                        aria-label="Уменьшить количество"
                      >
                        <Minus className="h-4 w-4" />
                      </button>
                      <span className="w-8 text-center text-sm font-extrabold text-slate-900">{item.quantity}</span>
                      <button
                        onClick={() => setQty(item.product.id, item.quantity + 1)}
                        className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 transition-colors hover:bg-[#E9EEFE] hover:text-[#112353]"
                        aria-label="Увеличить количество"
                      >
                        <Plus className="h-4 w-4" />
                      </button>
                    </div>
                    <p className="text-base font-extrabold text-slate-900">{formatMoney(item.product.price * item.quantity)}</p>
                    {item.hasInsurance && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#E9EEFE] px-2.5 py-1 text-xs font-extrabold text-[#3860BA]">
                        <ShieldCheck className="h-3.5 w-3.5" /> Застраховано
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="mt-4">
                <InsuranceWidget
                  product={item.product}
                  quantity={item.quantity}
                  hasInsurance={item.hasInsurance}
                  onToggle={(value) => toggleInsurance(item.product.id, value)}
                  onBuy={() => buyOne(item)}
                  buying={buyingId === item.product.id}
                />
              </div>
            </Card>
          ))}

          <button
            onClick={clear}
            className="text-sm font-bold text-slate-400 underline-offset-2 transition-colors hover:text-red-600 hover:underline"
          >
            Очистить корзину
          </button>
        </div>

        <div className="h-fit lg:sticky lg:top-24">
          <Card className="summary-card p-5">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-extrabold text-slate-900">Итого</h2>
              <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#E9EEFE] text-[#3860BA]">
                <ShoppingCart className="h-5 w-5" />
              </span>
            </div>
            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="font-semibold text-slate-500">Товары</dt>
                <dd className="font-extrabold text-slate-900">{formatMoney(totals.goods)}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="font-semibold text-slate-500">Страхование ({insuredCount})</dt>
                <dd className="font-extrabold text-[#3860BA]">{formatMoney(totals.insurance)}</dd>
              </div>
              <div className="flex justify-between gap-3 border-t border-slate-200 pt-3">
                <dt className="font-extrabold text-slate-900">К оплате</dt>
                <dd className="text-lg font-extrabold text-slate-900">{formatMoney(totals.total)}</dd>
              </div>
            </dl>

            <div className="mt-4 flex items-center gap-2 rounded-2xl bg-[#E9EEFE] px-3 py-2.5">
              <img src="/images/fox-run.png" alt="" className="h-12 w-14 shrink-0 object-contain" loading="lazy" />
              <p className="text-xs font-bold leading-relaxed text-[#284E9C]">Оформление полиса займёт пару кликов — условия уже под рукой.</p>
            </div>

            <Button className="mt-4 w-full" size="lg" onClick={buyAll} disabled={buyingAll}>
              {buyingAll ? <Loader2 className="h-5 w-5 animate-spin" /> : <ShieldCheck className="h-5 w-5" />}
              Оформить полисы ({insuredCount})
            </Button>
            <p className="mt-3 text-center text-xs font-medium leading-relaxed text-slate-400">
              Товары без страхования можно оплатить отдельно после оформления полисов.
            </p>
            <Button variant="outline" className="mt-3 w-full" onClick={onGoCatalog}>
              Продолжить покупки <ArrowRight className="h-4 w-4" />
            </Button>
          </Card>
        </div>
      </div>
    </div>
  );
}
