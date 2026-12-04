import { useMemo, useState } from 'react';
import { Minus, Plus, Trash2, ShoppingCart, ShieldCheck, Loader2, ArrowRight } from 'lucide-react';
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
    const goods = items.reduce((s, i) => s + i.product.price * i.quantity, 0);
    const insurance = items
      .filter((i) => i.hasInsurance)
      .reduce((s, i) => s + insurancePriceFor(i.product.price) * i.quantity, 0);
    return { goods, insurance, total: goods + insurance };
  }, [items]);

  const insuredCount = items.filter((i) => i.hasInsurance).length;

  async function createPolicy(item: (typeof items)[number]) {
    // Имитируем задержку сети для красоты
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
    const insured = items.filter((i) => i.hasInsurance);
    if (insured.length === 0) {
      push('Нет полисов к оформлению', 'Отметьте «Защитить покупку» хотя бы у одного товара.');
      return;
    }
    setBuyingAll(true);
    try {
      for (const item of insured) await createPolicy(item);
      insured.forEach((i) => remove(i.product.id));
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
        title="Корзина пуста"
        text="Добавьте смартфон, ноутбук или наушники из каталога — и ассистент предложит защиту прямо в корзине."
        action={
          <Button onClick={onGoCatalog}>
            <ShoppingCart className="h-4 w-4" /> Перейти в каталог
          </Button>
        }
      />
    );
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
      <div className="space-y-4">
        {items.map((item) => (
          <Card key={item.product.id} className="p-4 sm:p-5">
            <div className="flex gap-4">
              <img
                src={item.product.image}
                alt={item.product.name}
                className="h-24 w-24 shrink-0 rounded-2xl object-cover bg-slate-100 sm:h-28 sm:w-28"
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{item.product.category}</p>
                    <h3 className="mt-0.5 text-base font-bold text-slate-900">{item.product.name}</h3>
                    <p className="mt-1 text-sm text-slate-500">{formatMoney(item.product.price)} за единицу</p>
                  </div>
                  <button
                    onClick={() => remove(item.product.id)}
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-slate-400 hover:bg-red-50 hover:text-red-600"
                    aria-label="Удалить товар"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-3">
                  <div className="flex items-center gap-1 rounded-full border border-slate-200 p-1">
                    <button
                      onClick={() => setQty(item.product.id, item.quantity - 1)}
                      className="flex h-8 w-8 items-center justify-center rounded-full hover:bg-slate-100"
                      aria-label="Уменьшить количество"
                    >
                      <Minus className="h-4 w-4" />
                    </button>
                    <span className="w-8 text-center text-sm font-bold">{item.quantity}</span>
                    <button
                      onClick={() => setQty(item.product.id, item.quantity + 1)}
                      className="flex h-8 w-8 items-center justify-center rounded-full hover:bg-slate-100"
                      aria-label="Увеличить количество"
                    >
                      <Plus className="h-4 w-4" />
                    </button>
                  </div>
                  <p className="text-base font-extrabold text-slate-900">
                    {formatMoney(item.product.price * item.quantity)}
                  </p>
                  {item.hasInsurance && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-bold text-emerald-800">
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
                onToggle={(v) => toggleInsurance(item.product.id, v)}
                onBuy={() => buyOne(item)}
                buying={buyingId === item.product.id}
              />
            </div>
          </Card>
        ))}

        <button onClick={clear} className="text-sm font-medium text-slate-400 underline-offset-2 hover:text-red-600 hover:underline">
          Очистить корзину
        </button>
      </div>

      {/* Summary */}
      <div className="lg:sticky lg:top-20 h-fit">
        <Card className="p-5">
          <h3 className="text-base font-bold text-slate-900">Итого</h3>
          <dl className="mt-4 space-y-2.5 text-sm">
            <div className="flex justify-between">
              <dt className="text-slate-500">Товары</dt>
              <dd className="font-semibold text-slate-900">{formatMoney(totals.goods)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Страхование ({insuredCount})</dt>
              <dd className="font-semibold text-emerald-700">{formatMoney(totals.insurance)}</dd>
            </div>
            <div className="border-t border-slate-100 pt-3 flex justify-between">
              <dt className="font-bold text-slate-900">К оплате</dt>
              <dd className="text-lg font-extrabold text-slate-900">{formatMoney(totals.total)}</dd>
            </div>
          </dl>
          <Button className="mt-5 w-full" size="lg" onClick={buyAll} disabled={buyingAll}>
            {buyingAll ? <Loader2 className="h-5 w-5 animate-spin" /> : <ShieldCheck className="h-5 w-5" />}
            Оформить полисы ({insuredCount})
          </Button>
          <p className="mt-3 text-center text-xs leading-relaxed text-slate-400">
            Товары без страхования можно оплатить отдельно после оформления полисов.
          </p>
          <Button variant="outline" className="mt-3 w-full" onClick={onGoCatalog}>
            Продолжить покупки <ArrowRight className="h-4 w-4" />
          </Button>
        </Card>
      </div>
    </div>
  );
}