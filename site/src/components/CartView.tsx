import { useMemo, useState } from 'react';
import { ArrowRight, Loader2, Minus, Plus, ShieldCheck, ShoppingCart, Trash2 } from 'lucide-react';
import { formatMoney } from '@/data';
import { useCart, useToast } from '@/store';
import {
  addCartItem,
  checkout,
  createCart,
  createInsuranceOffer,
  getApiErrorMessage,
  getOrder,
  getPolicy,
  getValueNarrative,
  ShopApiError,
  type OrderDto,
  type PolicyDto,
  type ValueNarrativeDto,
} from '@/api/shopApi';
import { saveCheckout } from '@/api/orderHistory';
import { Button, Card, EmptyState, Input } from './ui';
import { CheckoutConfirmation, type CheckoutConfirmationPurchase } from './CheckoutConfirmation';
import { InsuranceWidget } from './InsuranceWidget';

interface CheckoutCustomer {
  name: string;
  contact: string;
}

type CustomerFieldErrors = Partial<Record<keyof CheckoutCustomer | 'personalDataConsent', string>>;

interface CreatedPolicy {
  order: OrderDto;
  policy: PolicyDto;
  premium: number;
  cartId: string;
  narrativeRequest: Promise<ValueNarrativeDto | null>;
}

interface CheckoutCompletion {
  purchases: CheckoutConfirmationPurchase[];
  warning?: string;
}

// crypto.randomUUID is only available in secure contexts; keep checkout working over http://<IP>.
function uuidV4(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (character) => {
    const randomNibble = Math.floor(Math.random() * 16);
    const value = character === 'x' ? randomNibble : (randomNibble & 0x3) | 0x8;
    return value.toString(16);
  });
}

export function CartView({ onGoCatalog, onGoPolicies }: { onGoCatalog: () => void; onGoPolicies: () => void }) {
  const { items, remove, setQty, toggleInsurance, clear, cartLoading, cartError } = useCart();
  const { push } = useToast();
  const [buyingId, setBuyingId] = useState<string | null>(null);
  const [buyingAll, setBuyingAll] = useState(false);
  const [customer, setCustomer] = useState<CheckoutCustomer>({ name: '', contact: '' });
  const [personalDataConsent, setPersonalDataConsent] = useState(false);
  const [customerErrors, setCustomerErrors] = useState<CustomerFieldErrors>({});
  const [checkoutCompletion, setCheckoutCompletion] = useState<CheckoutCompletion | null>(null);

  const goodsTotal = useMemo(() => items.reduce((sum, item) => sum + item.lineTotal, 0), [items]);
  const insuredCount = items.filter((item) => item.hasInsurance).length;

  function updateCustomer(field: keyof CheckoutCustomer, value: string) {
    setCustomer((current) => ({ ...current, [field]: value }));
    setCustomerErrors((current) => ({ ...current, [field]: undefined }));
  }

  function getCheckoutCustomer(): CheckoutCustomer | null {
    const name = customer.name.trim();
    const contact = customer.contact.trim();
    const errors: CustomerFieldErrors = {};

    if (!name) errors.name = 'Укажите имя покупателя.';
    else if (name.length > 200) errors.name = 'Имя должно быть не длиннее 200 символов.';

    if (!contact) {
      errors.contact = 'Укажите email или номер телефона для связи.';
    } else if (contact.length > 200) {
      errors.contact = 'Контакт должен быть не длиннее 200 символов.';
    } else {
      const isEmail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(contact);
      const phoneDigits = contact.replace(/\D/g, '');
      const isPhone = /^\+?[\d\s().-]+$/.test(contact) && phoneDigits.length >= 10 && phoneDigits.length <= 15;
      if (!isEmail && !isPhone) errors.contact = 'Введите корректный email или номер телефона.';
    }
    // MVP consent is a client-side gate; the current Shop API contract does not persist this flag.
    if (!personalDataConsent) {
      errors.personalDataConsent = 'Подтвердите согласие на обработку персональных данных.';
    }

    setCustomerErrors(errors);
    if (Object.keys(errors).length > 0) {
      push(
        'Проверьте данные покупателя',
        'Укажите имя и корректный контакт, а также подтвердите согласие на обработку персональных данных.',
      );
      return null;
    }
    return { name, contact };
  }

  async function createPolicy(item: (typeof items)[number], buyer: CheckoutCustomer): Promise<CreatedPolicy> {
    // Keep the existing per-device flow: each selected device gets its own API cart, offer and order.
    const temporaryCart = await createCart();
    const filledCart = await addCartItem(temporaryCart.id, item.product.id, item.quantity);
    // Prefetch the per-purchase explanation before checkout and carry it into the confirmation screen.
    const narrativeRequest = getValueNarrative(filledCart.id)
      .then(({ narrative }) => narrative)
      .catch(() => null);
    const offerResponse = await createInsuranceOffer(filledCart.id);
    const idempotencyKey = `lispolis-${uuidV4()}`;

    try {
      const result = await checkout({
        cart_id: filledCart.id,
        offer_id: offerResponse.offer.id,
        insurance_decision: 'accepted',
        customer: buyer,
      }, idempotencyKey);
      const returnedPolicy = result.policy || result.order.policy;
      if (!returnedPolicy) {
        throw new ShopApiError('Заказ оформлен, но API не вернул данные полиса.', 502, 'INVALID_RESPONSE');
      }

      let policy = returnedPolicy;
      try {
        policy = await getPolicy(returnedPolicy.id);
      } catch {
        // Use the policy included in checkout if the follow-up read is temporarily unavailable.
      }
      saveCheckout(result.order, policy);
      return {
        order: result.order,
        policy,
        premium: offerResponse.offer.premium,
        cartId: filledCart.id,
        narrativeRequest,
      };
    } catch (error) {
      const orderId = error instanceof ShopApiError ? error.details.order_id : undefined;
      const policyId = error instanceof ShopApiError ? error.details.policy_id : undefined;
      if (typeof orderId === 'string' && typeof policyId === 'string') {
        try {
          const [order, policy] = await Promise.all([getOrder(orderId), getPolicy(policyId)]);
          saveCheckout(order, policy);
          return {
            order,
            policy,
            premium: offerResponse.offer.premium,
            cartId: filledCart.id,
            narrativeRequest,
          };
        } catch {
          // Preserve the original checkout error if the recovery reads also fail.
        }
      }
      throw error;
    }
  }

  async function buyOne(item: (typeof items)[number]) {
    const buyer = getCheckoutCustomer();
    if (!buyer) return;

    setBuyingId(item.product.id);
    try {
      const created = await createPolicy(item, buyer);
      const purchase: CheckoutConfirmationPurchase = { ...created, item };
      try {
        await remove(item.product.id);
        setCheckoutCompletion({ purchases: [purchase] });
      } catch (error) {
        const warning = `Не удалось обновить исходную корзину: ${getApiErrorMessage(error)}`;
        setCheckoutCompletion({ purchases: [purchase], warning });
        push('Покупка оформлена', warning);
      }
    } catch (error) {
      push('Ошибка оформления', getApiErrorMessage(error));
    } finally {
      setBuyingId(null);
    }
  }

  async function buyAll() {
    const selected = items.filter((item) => item.hasInsurance);
    if (selected.length === 0) {
      push('Нет полисов к оформлению', 'Отметьте «Защитить покупку» хотя бы у одного товара.');
      return;
    }

    const buyer = getCheckoutCustomer();
    if (!buyer) return;

    setBuyingAll(true);
    const completedPurchases: CheckoutConfirmationPurchase[] = [];
    let failedMessage: string | null = null;

    for (const item of selected) {
      setBuyingId(item.product.id);
      try {
        const created = await createPolicy(item, buyer);
        completedPurchases.push({ ...created, item });
        await remove(item.product.id);
      } catch (error) {
        failedMessage = getApiErrorMessage(error);
        break;
      }
    }

    setBuyingId(null);
    setBuyingAll(false);

    if (completedPurchases.length > 0) {
      const warning = failedMessage
        ? `Часть заказов не удалось оформить. Оставшиеся товары находятся в корзине. ${failedMessage}`
        : undefined;
      setCheckoutCompletion({ purchases: completedPurchases, ...(warning ? { warning } : {}) });
      if (warning) push('Оформление выполнено частично', warning);
    } else if (failedMessage) {
      push('Ошибка оформления', failedMessage);
    }
  }

  function handleCartAction(action: Promise<void>) {
    void action.catch((error: unknown) => push('Не удалось обновить корзину', getApiErrorMessage(error)));
  }

  if (checkoutCompletion) {
    return (
      <CheckoutConfirmation
        purchases={checkoutCompletion.purchases}
        warning={checkoutCompletion.warning}
        onGoCatalog={onGoCatalog}
        onGoPolicies={onGoPolicies}
      />
    );
  }

  if (cartLoading && items.length === 0) {
    return (
      <Card className="flex items-center justify-center gap-2 px-6 py-16 text-sm font-semibold text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-[#6595FE]" /> Загружаем корзину…
      </Card>
    );
  }

  if (items.length === 0) {
    return (
      <div className="space-y-4">
        {cartError && (
          <Card className="border-amber-200 bg-amber-50 p-4 text-sm font-semibold text-amber-900">{cartError}</Card>
        )}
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
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {cartError && (
        <Card className="border-amber-200 bg-amber-50 p-4 text-sm font-semibold text-amber-900">{cartError}</Card>
      )}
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
            <Card key={item.id} className="p-4 sm:p-5">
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
                      <p className="mt-1 text-sm font-medium text-slate-500">{formatMoney(item.unitPrice)} за единицу</p>
                    </div>
                    <button
                      onClick={() => handleCartAction(remove(item.product.id))}
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-slate-400 transition-colors hover:bg-red-50 hover:text-red-600"
                      aria-label={`Удалить ${item.product.name}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <div className="flex items-center gap-1 rounded-full border border-slate-200 bg-white p-1">
                      <button
                        onClick={() => handleCartAction(setQty(item.product.id, item.quantity - 1))}
                        className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 transition-colors hover:bg-[#E9EEFE] hover:text-[#112353]"
                        aria-label="Уменьшить количество"
                      >
                        <Minus className="h-4 w-4" />
                      </button>
                      <span className="w-8 text-center text-sm font-extrabold text-slate-900">{item.quantity}</span>
                      <button
                        onClick={() => handleCartAction(setQty(item.product.id, item.quantity + 1))}
                        className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 transition-colors hover:bg-[#E9EEFE] hover:text-[#112353]"
                        aria-label="Увеличить количество"
                      >
                        <Plus className="h-4 w-4" />
                      </button>
                    </div>
                    <p className="text-base font-extrabold text-slate-900">{formatMoney(item.lineTotal)}</p>
                    {item.hasInsurance && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#E9EEFE] px-2.5 py-1 text-xs font-extrabold text-[#3860BA]">
                        <ShieldCheck className="h-3.5 w-3.5" /> Защита выбрана
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="mt-4">
                <InsuranceWidget
                  product={item.product}
                  hasInsurance={item.hasInsurance}
                  onToggle={(value) => toggleInsurance(item.product.id, value)}
                  onBuy={() => buyOne(item)}
                  buying={buyingId === item.product.id || buyingAll}
                />
              </div>
            </Card>
          ))}

          <button
            onClick={() => handleCartAction(clear())}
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
            <form
              className="mt-5 space-y-4"
              noValidate
              onSubmit={(event) => {
                event.preventDefault();
                void buyAll();
              }}
            >
              <section className="space-y-3 border-t border-slate-100 pt-4" aria-labelledby="checkout-customer-heading">
                <div>
                  <h3 id="checkout-customer-heading" className="text-sm font-extrabold text-slate-900">Данные покупателя</h3>
                  <p className="mt-1 text-xs font-medium leading-relaxed text-slate-500">
                    Эти данные будут переданы магазину для оформления заказа.
                  </p>
                </div>

                <div>
                  <label htmlFor="checkout-customer-name" className="mb-1.5 block text-xs font-extrabold text-slate-600">
                    Имя и фамилия
                  </label>
                  <Input
                    id="checkout-customer-name"
                    name="customerName"
                    autoComplete="name"
                    maxLength={200}
                    required
                    value={customer.name}
                    onChange={(event) => updateCustomer('name', event.currentTarget.value)}
                    aria-invalid={Boolean(customerErrors.name)}
                    aria-describedby={customerErrors.name ? 'checkout-customer-name-error' : 'checkout-customer-name-help'}
                    placeholder="Например, Иван Петров"
                  />
                  {customerErrors.name ? (
                    <p id="checkout-customer-name-error" role="alert" className="mt-1.5 text-xs font-semibold text-red-700">
                      {customerErrors.name}
                    </p>
                  ) : (
                    <p id="checkout-customer-name-help" className="mt-1.5 text-xs text-slate-400">Обязательное поле.</p>
                  )}
                </div>

                <div>
                  <label htmlFor="checkout-customer-contact" className="mb-1.5 block text-xs font-extrabold text-slate-600">
                    Email или телефон
                  </label>
                  <Input
                    id="checkout-customer-contact"
                    name="customerContact"
                    type="text"
                    maxLength={200}
                    required
                    value={customer.contact}
                    onChange={(event) => updateCustomer('contact', event.currentTarget.value)}
                    aria-invalid={Boolean(customerErrors.contact)}
                    aria-describedby={customerErrors.contact ? 'checkout-customer-contact-error' : 'checkout-customer-contact-help'}
                    placeholder="name@example.com или +7 900 000-00-00"
                  />
                  {customerErrors.contact ? (
                    <p id="checkout-customer-contact-error" role="alert" className="mt-1.5 text-xs font-semibold text-red-700">
                      {customerErrors.contact}
                    </p>
                  ) : (
                    <p id="checkout-customer-contact-help" className="mt-1.5 text-xs text-slate-400">
                      Укажите контакт для связи по заказу.
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="checkout-personal-data-consent" className="flex cursor-pointer items-start gap-2.5 text-xs font-medium leading-relaxed text-slate-700">
                    <input
                      id="checkout-personal-data-consent"
                      name="personalDataConsent"
                      type="checkbox"
                      required
                      checked={personalDataConsent}
                      onChange={(event) => {
                        setPersonalDataConsent(event.currentTarget.checked);
                        setCustomerErrors((current) => ({ ...current, personalDataConsent: undefined }));
                      }}
                      aria-invalid={Boolean(customerErrors.personalDataConsent)}
                      aria-describedby={customerErrors.personalDataConsent ? 'checkout-consent-error' : 'checkout-consent-help'}
                      className="mt-0.5 h-4 w-4 shrink-0 accent-[#3860BA]"
                    />
                    <span>Я согласен на обработку персональных данных.</span>
                  </label>
                  {customerErrors.personalDataConsent ? (
                    <p id="checkout-consent-error" role="alert" className="mt-1.5 text-xs font-semibold text-red-700">
                      {customerErrors.personalDataConsent}
                    </p>
                  ) : (
                    <p id="checkout-consent-help" className="mt-1.5 pl-6 text-xs text-slate-400">
                      Подтвердите согласие, чтобы продолжить оформление.
                    </p>
                  )}
                </div>
              </section>

              <dl className="space-y-3 text-sm">
                <div className="flex justify-between gap-3">
                  <dt className="font-semibold text-slate-500">Товары</dt>
                  <dd className="font-extrabold text-slate-900">{formatMoney(goodsTotal)}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="font-semibold text-slate-500">Страхование ({insuredCount})</dt>
                  <dd className="text-right font-extrabold text-[#3860BA]">по предложению магазина</dd>
                </div>
                <div className="flex justify-between gap-3 border-t border-slate-200 pt-3">
                  <dt className="font-extrabold text-slate-900">Сумма товаров</dt>
                  <dd className="text-lg font-extrabold text-slate-900">{formatMoney(goodsTotal)}</dd>
                </div>
              </dl>

              <div className="flex items-center gap-2 rounded-2xl bg-[#E9EEFE] px-3 py-2.5">
                <img src="/images/fox-run.png" alt="" className="h-12 w-14 shrink-0 object-contain" loading="lazy" />
                <p className="text-xs font-bold leading-relaxed text-[#284E9C]">Для каждой выбранной покупки магазин рассчитает премию и условия полиса.</p>
              </div>

              <Button type="submit" className="w-full" size="lg" disabled={buyingAll}>
                {buyingAll ? <Loader2 className="h-5 w-5 animate-spin" /> : <ShieldCheck className="h-5 w-5" />}
                Оформить полисы ({insuredCount})
              </Button>
              <p className="text-center text-xs font-medium leading-relaxed text-slate-400">
                Премия появится в предложении магазина и будет показана после оформления.
              </p>
            </form>
            <Button type="button" variant="outline" className="mt-3 w-full" onClick={onGoCatalog}>
              Продолжить покупки <ArrowRight className="h-4 w-4" />
            </Button>
          </Card>
        </div>
      </div>
    </div>
  );
}
