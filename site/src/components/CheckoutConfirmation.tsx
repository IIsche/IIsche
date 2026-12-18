import { useCallback, useState } from 'react';
import { ArrowRight, FileCheck2, ShieldCheck } from 'lucide-react';
import type { Claim, CartItem } from '@/types';
import { formatMoney } from '@/data';
import type { OrderDto, PolicyDto, ValueNarrativeDto } from '@/api/shopApi';
import { toUiPolicy } from '@/api/orderHistory';
import { Badge, Button, Card } from './ui';
import { ClaimAssistSection, ClaimFeaturePanel } from './ClaimFeatures';
import { PolicyReceiptCard } from './PolicyReceiptCard';
import { ValueNarrativePanel } from './ValueNarrativePanel';

export interface CheckoutConfirmationPurchase {
  item: CartItem;
  order: OrderDto;
  policy: PolicyDto;
  premium: number;
  cartId: string;
  narrativeRequest: Promise<ValueNarrativeDto | null>;
}

export function CheckoutConfirmation({
  purchases,
  warning,
  onGoCatalog,
  onGoPolicies,
}: {
  purchases: CheckoutConfirmationPurchase[];
  warning?: string;
  onGoCatalog: () => void;
  onGoPolicies: () => void;
}) {
  const [claimsByPolicy, setClaimsByPolicy] = useState<Record<string, Claim[]>>({});
  const [denialPanelIds, setDenialPanelIds] = useState<string[]>([]);
  const [policyStatuses, setPolicyStatuses] = useState<Record<string, string>>({});
  const updatePolicyStatus = useCallback((policyId: string, status: string) => {
    const uiStatus = status === 'issued' ? 'active' : status;
    setPolicyStatuses((current) => current[policyId] === uiStatus ? current : { ...current, [policyId]: uiStatus });
  }, []);
  const total = purchases.reduce((sum, purchase) => sum + purchase.order.grand_total, 0);
  const totalPremium = purchases.reduce((sum, purchase) => sum + purchase.premium, 0);

  return (
    <div className="space-y-5">
      <Card className="border-[#B9CCFB] bg-gradient-to-br from-white via-[#F5F7FF] to-[#FFF8F0] p-5 sm:p-7">
        <div className="flex items-start gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#E9EEFE] text-[#3860BA]">
            <FileCheck2 className="h-5 w-5" />
          </span>
          <div>
            <p className="text-xs font-extrabold uppercase tracking-[0.15em] text-[#3860BA]">Покупка подтверждена</p>
            <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-[#112353] sm:text-3xl">
              {purchases.length === 1 ? 'Заказ оформлен' : 'Заказы оформлены'}
            </h1>
            <p className="mt-2 text-sm font-medium leading-relaxed text-slate-600">
              Проверьте оформленные товары. Ниже можно посмотреть условия защиты для каждой покупки.
            </p>
          </div>
        </div>

        {warning && (
          <p role="alert" className="mt-4 rounded-2xl border border-amber-200 bg-amber-50 p-3 text-sm font-semibold leading-relaxed text-amber-950">
            {warning}
          </p>
        )}

        <section aria-labelledby="checkout-confirmation-items" className="mt-5 space-y-3">
          <h2 id="checkout-confirmation-items" className="text-sm font-extrabold text-slate-800">Оформленные товары</h2>
          {purchases.map((purchase) => {
            const currentStatus = policyStatuses[purchase.policy.id] ?? purchase.policy.status;
            const status = getPolicyStatus(currentStatus);
            return (
              <article key={purchase.order.id} className="rounded-2xl border border-white bg-white/90 p-4 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-3">
                    <img
                      src={purchase.item.product.image}
                      alt=""
                      className="h-16 w-16 shrink-0 rounded-xl bg-[#F5F7FF] object-cover"
                    />
                    <div className="min-w-0">
                      <h3 className="font-extrabold text-slate-900">{purchase.item.product.name}</h3>
                      <p className="mt-1 text-xs font-medium text-slate-500">
                        {purchase.item.quantity} × {formatMoney(purchase.item.unitPrice)}
                      </p>
                      {purchase.policy.policy_number && (
                        <p className="mt-1 text-xs font-semibold text-slate-500">Полис {purchase.policy.policy_number}</p>
                      )}
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-base font-extrabold text-slate-900">{formatMoney(purchase.item.lineTotal)}</p>
                    <Badge tone={status.tone} className="mt-1">{status.label}</Badge>
                  </div>
                </div>
                <dl className="mt-3 grid gap-2 border-t border-slate-100 pt-3 text-xs sm:grid-cols-3">
                  <div>
                    <dt className="font-semibold text-slate-500">Премия по предложению</dt>
                    <dd className="mt-0.5 font-extrabold text-[#3860BA]">{formatMoney(purchase.premium)}</dd>
                  </div>
                  <div>
                    <dt className="font-semibold text-slate-500">Итого в заказе</dt>
                    <dd className="mt-0.5 font-extrabold text-slate-900">{formatMoney(purchase.order.grand_total)}</dd>
                  </div>
                  <div>
                    <dt className="font-semibold text-slate-500">Номер заказа</dt>
                    <dd className="mt-0.5 break-all font-extrabold text-slate-900">{purchase.order.id}</dd>
                  </div>
                </dl>
              </article>
            );
          })}
          {purchases.length > 1 && (
            <div className="flex flex-wrap justify-between gap-2 rounded-2xl bg-[#E9EEFE] px-4 py-3 text-sm">
              <span className="font-bold text-[#284E9C]">Всего по оформленным заказам</span>
              <span className="font-extrabold text-[#112353]">{formatMoney(total)}</span>
            </div>
          )}
          {purchases.length > 1 && (
            <p className="text-xs font-medium text-slate-500">Сумма премий по предложениям: {formatMoney(totalPremium)}.</p>
          )}
        </section>
      </Card>

      <section aria-labelledby="checkout-value-narrative" className="space-y-3">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.15em] text-[#3860BA]">Условия после оформления</p>
          <h2 id="checkout-value-narrative" className="mt-1 text-xl font-extrabold text-slate-900">Защита по каждой покупке</h2>
          <p className="mt-1 text-sm font-medium text-slate-500">
            Условия загружаются отдельно для каждого оформленного товара.
          </p>
        </div>
        {purchases.map((purchase) => (
          <div key={`narrative-${purchase.order.id}`} className="space-y-2">
            <h3 className="flex items-center gap-2 px-1 text-sm font-extrabold text-slate-800">
              <ShieldCheck className="h-4 w-4 text-[#3860BA]" /> {purchase.item.product.name}
            </h3>
            {purchase.policy.status === 'failed' ? (
              <Card className="border-amber-200 bg-amber-50 p-4 text-sm font-medium text-amber-950">
                Полис не выпущен. Условия защиты будут доступны после успешного оформления.
              </Card>
            ) : (
              <ValueNarrativePanel
                cartId={purchase.cartId}
                itemCount={1}
                itemsKey={`${purchase.item.product.id}:${purchase.item.quantity}`}
                offerNarrative={null}
                narrativeRequest={purchase.narrativeRequest}
                onGoCatalog={onGoCatalog}
              />
            )}
          </div>
        ))}
      </section>

      <section aria-labelledby="checkout-policy-actions" className="space-y-4">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.15em] text-[#3860BA]">Полис и страховой случай</p>
          <h2 id="checkout-policy-actions" className="mt-1 text-xl font-extrabold text-slate-900">Документы и помощь после покупки</h2>
          <p className="mt-1 text-sm font-medium text-slate-500">
            Квитанция появится после выпуска полиса. Claim Assist доступен после его активации — заявление нельзя отправить раньше.
          </p>
        </div>
        {purchases.map((purchase) => {
          const uiPolicy = toUiPolicy({
            orderId: purchase.order.id,
            policyId: purchase.policy.id,
            order: purchase.order,
            policy: purchase.policy,
            claims: [],
            savedAt: purchase.order.created_at,
          });
          const currentUiPolicy = {
            ...uiPolicy,
            status: policyStatuses[purchase.policy.id] ?? uiPolicy.status,
          };
          const policyClaims = claimsByPolicy[purchase.policy.id] ?? [];

          return (
            <article key={`policy-actions-${purchase.order.id}`} className="space-y-3 rounded-3xl border border-[#D7E2FD] bg-[#F8FAFF] p-4 sm:p-5">
              <h3 className="text-sm font-extrabold text-slate-900">{purchase.item.product.name}</h3>
              {currentUiPolicy.status === 'failed' ? (
                <Card className="border-amber-200 bg-amber-50 p-4 text-sm font-medium text-amber-950">
                  Полис не выпущен, поэтому квитанция недоступна.
                </Card>
              ) : (
                <PolicyReceiptCard
                  policyId={purchase.policy.id}
                  initialStatus={purchase.policy.status}
                  active
                  onPolicyStatusChange={updatePolicyStatus}
                />
              )}

              {currentUiPolicy.status === 'failed' ? (
                <Card className="border-amber-200 bg-amber-50 p-4 text-sm font-medium text-amber-950">
                  Полис не выпущен, поэтому подать заявление по нему нельзя.
                </Card>
              ) : (
                <div className="space-y-2">
                  <p className="text-xs font-extrabold uppercase tracking-[0.13em] text-[#3860BA]">Claim Assist</p>
                  <ClaimAssistSection
                    policy={currentUiPolicy}
                    orderId={purchase.order.id}
                    onClaimCreated={(claim) => {
                      setClaimsByPolicy((current) => ({
                        ...current,
                        [purchase.policy.id]: [...(current[purchase.policy.id] ?? []), claim],
                      }));
                      if (claim.verdict === 'Отказ') {
                        setDenialPanelIds((current) => current.includes(claim.id) ? current : [...current, claim.id]);
                      }
                    }}
                  />
                </div>
              )}

              {policyClaims.filter((claim) => claim.verdict === 'Отказ' || denialPanelIds.includes(claim.id)).map((claim) => (
                <div
                  key={`denial-${claim.id}`}
                  className={`rounded-2xl border p-3 ${claim.verdict === 'Отказ' ? 'border-red-200 bg-red-50/50' : 'border-[#D7E2FD] bg-[#F5F7FF]'}`}
                >
                  <p className={`text-xs font-extrabold uppercase tracking-[0.13em] ${claim.verdict === 'Отказ' ? 'text-red-700' : 'text-[#284E9C]'}`}>
                    {claim.verdict === 'Отказ' ? 'Explain Denial · разбор отказа' : 'Результат Explain Denial / апелляции'}
                  </p>
                  <ClaimFeaturePanel
                    claim={claim}
                    productPrice={uiPolicy.productPrice}
                    onUpdated={(updatedClaim) => {
                      setClaimsByPolicy((current) => ({
                        ...current,
                        [purchase.policy.id]: (current[purchase.policy.id] ?? []).map((savedClaim) => (
                          savedClaim.id === updatedClaim.id ? updatedClaim : savedClaim
                        )),
                      }));
                    }}
                  />
                </div>
              ))}
            </article>
          );
        })}
      </section>

      <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
        <Button variant="outline" onClick={onGoCatalog}>Продолжить покупки <ArrowRight className="h-4 w-4" /></Button>
        <Button onClick={onGoPolicies}>Перейти к полисам <ShieldCheck className="h-4 w-4" /></Button>
      </div>
    </div>
  );
}

function getPolicyStatus(status: string): { label: string; tone: 'success' | 'amber' | 'red' | 'slate' } {
  if (status === 'issued' || status === 'active') return { label: 'Полис выпущен', tone: 'success' };
  if (status === 'issuing') return { label: 'Полис оформляется', tone: 'amber' };
  if (status === 'failed') return { label: 'Полис не выпущен', tone: 'red' };
  return { label: `Статус: ${status}`, tone: 'slate' };
}
