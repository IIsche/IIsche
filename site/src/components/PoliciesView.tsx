import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowRight, Banknote, CalendarDays, ChevronDown, FileCheck2, Loader2, Quote, ShieldCheck, XCircle } from 'lucide-react';
import type { Claim, Product } from '@/types';
import { formatMoney, formatPercent } from '@/data';
import { getApiErrorMessage, getProductCoverage, labelRisk, type CoverageDto, type DemoClaimResponseDto } from '@/api/shopApi';
import { refreshOrderHistory, toUiClaim, toUiPolicy, type StoredCheckout } from '@/api/orderHistory';
import { formatIsoDate, formatIsoDateTime } from '@/data/dates';
import { useCart } from '@/store';
import { Badge, Button, Card, EmptyState } from './ui';
import { cn } from './ui';
import { PolicyReceiptCard } from './PolicyReceiptCard';
import { ClaimAssistSection, ClaimFeaturePanel } from './ClaimFeatures';

const POLICY_MASCOTS = [
  '/images/fox-peek.png',
  '/images/fox-heart.png',
  '/images/fox-run.png',
  '/images/fox-thinking.png',
  '/images/fox-happy.png',
];

export function PoliciesView({ onGoCatalog }: { onGoCatalog: () => void }) {
  const { products } = useCart();
  const [history, setHistory] = useState<StoredCheckout[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedPolicyId, setExpandedPolicyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    const entries = await refreshOrderHistory();
    setHistory(entries);
    setExpandedPolicyId(entries[0]?.policyId ?? null);
    setLoading(false);
  }, []);

  useEffect(() => {
    // Load the browser's saved checkout IDs and refresh each policy through the Shop API.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const policies = useMemo(() => history.map(toUiPolicy), [history]);
  const claims = useMemo(
    () => history.flatMap((entry) => entry.claims.map(({ eventName, response, uiClaim }) =>
      uiClaim || toUiClaim(entry.policyId, eventName, response),
    )),
    [history],
  );

  if (loading) {
    return (
      <Card className="flex items-center justify-center gap-2 px-6 py-16 text-sm font-semibold text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-[#6595FE]" /> Загружаем полисы…
      </Card>
    );
  }

  if (policies.length === 0) {
    return (
      <EmptyState
        eyebrow="Мои полисы"
        title="Пока нечего защищать"
        text="Добавьте технику в корзину, отметьте защиту и оформите полис — здесь появятся сохранённые заказы и страховые случаи."
        image="/images/fox-heart.png"
        imageAlt="Довольный лисёнок с сердечком"
        action={
          <Button onClick={onGoCatalog}>
            <ShieldCheck className="h-4 w-4" /> В каталог
          </Button>
        }
      />
    );
  }

  const activeCount = policies.filter((policy) => policy.status === 'active' || policy.status === 'issued').length;
  const claimsByPolicy = new Map<string, Claim[]>();
  claims.forEach((claim) => {
    const list = claimsByPolicy.get(claim.policyId) ?? [];
    list.push(claim);
    claimsByPolicy.set(claim.policyId, list);
  });
  const productsById = new Map<string, Product>(products.map((product) => [product.id, product]));

  function addClaimToHistory(policyId: string, claim: Claim, eventName: string, response: DemoClaimResponseDto) {
    setHistory((entries) => entries.map((entry) => {
      if (entry.policyId !== policyId) return entry;
      const exists = entry.claims.some((saved) => saved.response.claim_id === claim.id || saved.response.claim.id === claim.id);
      const savedClaim = { eventName, response, uiClaim: claim };
      return {
        ...entry,
        claims: exists
          ? entry.claims.map((saved) => saved.response.claim_id === claim.id || saved.response.claim.id === claim.id
            ? savedClaim
            : saved)
          : [savedClaim, ...entry.claims],
      };
    }));
  }

  function updateClaimInHistory(policyId: string, claim: Claim) {
    setHistory((entries) => entries.map((entry) => entry.policyId !== policyId ? entry : {
      ...entry,
      claims: entry.claims.map((saved) => saved.response.claim_id === claim.id || saved.response.claim.id === claim.id
        ? { ...saved, uiClaim: claim }
        : saved),
    }));
  }

  return (
    <div className="space-y-5 sm:space-y-6">
      <section className="policies-hero relative overflow-hidden rounded-[30px] border p-5 sm:p-8 lg:p-9">
        <div className="policies-hero-orbit absolute -right-12 -top-20 h-64 w-64 rounded-full sm:right-6 sm:top-[-5.5rem] sm:h-80 sm:w-80" />
        <div className="relative z-10 max-w-3xl pr-20 sm:pr-32">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/75 px-3 py-1.5 text-[11px] font-extrabold uppercase tracking-[0.12em] text-[#3860BA] shadow-sm">
            <ShieldCheck className="h-3.5 w-3.5" /> ЛисПолис · ваша защита
          </span>
          <h1 className="mt-3 text-[26px] font-extrabold leading-[1.1] tracking-tight text-[#112353] sm:text-4xl">
            Мои страховые полисы
          </h1>
          <p className="mt-2 max-w-xl text-sm font-medium leading-relaxed text-slate-600 sm:text-base">
            Заказы хранятся в магазине, а их номера и полисы — в этом браузере для демонстрации.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/80 bg-white/80 px-3 py-1.5 text-xs font-extrabold text-[#247A45] shadow-sm">
              <span className="h-2 w-2 rounded-full bg-[#36A267]" /> Активных: {activeCount}
            </span>
            <span className="inline-flex items-center gap-2 rounded-full border border-white/80 bg-white/80 px-3 py-1.5 text-xs font-extrabold text-[#3860BA] shadow-sm">
              <FileCheck2 className="h-3.5 w-3.5" /> Полисов: {policies.length}
            </span>
          </div>
        </div>
        <img
          src="/images/fox-happy.png"
          alt="Лисёнок радуется активной защите"
          className="absolute -bottom-1 -right-4 z-10 w-28 object-contain drop-shadow-[0_12px_18px_rgba(17,35,83,0.12)] sm:right-3 sm:w-40 lg:right-8 lg:w-48"
          loading="lazy"
        />
      </section>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.16em] text-[#3860BA]">История покупок</p>
          <h2 className="mt-1 text-xl font-extrabold tracking-tight text-slate-900 sm:text-2xl">Техника под защитой</h2>
        </div>
        <span className="text-xs font-semibold text-slate-500">Нажмите «Подробнее», чтобы увидеть условия</span>
      </div>

      <div className="space-y-4">
        {policies.map((policy, index) => {
          const product = productsById.get(policy.productId);
          const checkoutEntry = history.find((entry) => entry.policyId === policy.id);
          const mascot = POLICY_MASCOTS[index % POLICY_MASCOTS.length];
          const policyClaims = claimsByPolicy.get(policy.id) ?? [];
          const expanded = expandedPolicyId === policy.id;
          const expiryDate = policy.endsAt ? new Date(policy.endsAt) : getPolicyExpiry(policy.createdAt);
          const active = policy.status === 'active' || policy.status === 'issued';
          const category = product?.category ?? 'Устройство';
          const theme = getPolicyTheme(category);

          return (
            <Card key={policy.id} className={cn('policy-card relative overflow-hidden p-4 sm:p-5', theme.card)}>
              <div className="grid grid-cols-[minmax(0,1fr)_100px] items-center gap-3 sm:grid-cols-[minmax(0,1fr)_184px] sm:gap-5">
                <div className="relative z-10 flex min-w-0 flex-col self-stretch py-1 sm:py-2">
                  <div className="flex min-w-0 items-start gap-3 pr-1 sm:gap-4">
                    <span className={cn('flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl sm:h-14 sm:w-14', theme.icon)}>
                      <ShieldCheck className="h-6 w-6 sm:h-7 sm:w-7" />
                    </span>
                    <div className="min-w-0 pt-0.5">
                      <p className="text-[10px] font-extrabold uppercase tracking-[0.13em] text-slate-500 sm:text-xs">
                        Защита · {category.toLowerCase()}
                      </p>
                      <h3 className="mt-1 text-sm font-extrabold leading-snug text-slate-900 sm:text-lg">{policy.productName}</h3>
                      <p className="mt-1 text-[11px] font-bold text-slate-500 sm:text-xs">
                        Полис № {policy.policyNumber || policy.id.slice(0, 10).toUpperCase()}
                      </p>
                    </div>
                  </div>

                  <div className="mt-4 space-y-2 pl-[3.5rem] sm:mt-5 sm:space-y-2.5 sm:pl-[4.5rem]">
                    <p className="flex items-center gap-2 text-xs font-bold text-slate-700 sm:text-sm">
                      <CalendarDays className="h-4 w-4 shrink-0 text-[#3860BA]" />
                      {expiryDate && !Number.isNaN(expiryDate.getTime()) ? `Действует до ${formatDate(expiryDate)}` : 'Дата окончания не указана'}
                    </p>
                    <p className="flex items-center gap-2 text-xs font-bold text-slate-700 sm:text-sm">
                      <Banknote className="h-4 w-4 shrink-0 text-[#3860BA]" />
                      Премия · {formatMoney(policy.insurancePrice)}
                    </p>
                  </div>

                  <div className="mt-auto flex flex-wrap items-center gap-3 pl-[3.5rem] pt-4 sm:pl-[4.5rem]">
                    <Button
                      variant="outline"
                      size="sm"
                      aria-expanded={expanded}
                      aria-controls={`policy-details-${policy.id}`}
                      onClick={() => setExpandedPolicyId(expanded ? null : policy.id)}
                      className="h-9 rounded-full border-[#3860BA]/60 bg-white/90 px-4 text-[#112353]"
                    >
                      {expanded ? 'Свернуть' : 'Подробнее'}
                      <ChevronDown className={cn('h-4 w-4 transition-transform', expanded && 'rotate-180')} />
                    </Button>
                    <span className="hidden text-xs font-semibold text-slate-500 sm:inline">
                      {policyClaims.length === 0 ? 'Страховых случаев пока нет' : `Случаев: ${policyClaims.length}`}
                    </span>
                  </div>
                </div>

                <div className={cn('policy-art relative aspect-square overflow-hidden rounded-[22px] border border-white/80 shadow-sm sm:rounded-[28px]', theme.art)}>
                  {product?.image ? (
                    <img src={product.image} alt="" className="h-full w-full object-cover" loading="lazy" />
                  ) : (
                    <div className="flex h-full items-center justify-center text-[#3860BA]"><ShieldCheck className="h-14 w-14" /></div>
                  )}
                  <img
                    src={mascot}
                    alt=""
                    className="absolute bottom-0 right-[-4%] z-10 h-[82%] w-[82%] object-contain object-bottom drop-shadow-[0_7px_8px_rgba(17,35,83,0.14)]"
                    loading="lazy"
                  />
                  <div className="absolute bottom-2 left-2 z-20 flex h-8 w-8 items-center justify-center rounded-xl border border-white/80 bg-white/90 text-[#3860BA] shadow-sm sm:bottom-3 sm:left-3 sm:h-10 sm:w-10">
                    <ShieldCheck className="h-4 w-4 sm:h-5 sm:w-5" />
                  </div>
                </div>
              </div>

              <div className="absolute right-3 top-3 z-20 sm:right-5 sm:top-5">
                <PolicyStatus active={active} status={policy.status} />
              </div>

              <div
                id={`policy-details-${policy.id}`}
                className={cn('mt-5 border-t border-[#112353]/10 pt-5', expanded ? 'block' : 'hidden')}
              >
                {checkoutEntry && (
                  <PolicyReceiptCard
                    policyId={policy.id}
                    initialStatus={checkoutEntry.policy.status}
                    active={expanded}
                  />
                )}
                {checkoutEntry && (
                  <ClaimAssistSection
                    policy={policy}
                    orderId={checkoutEntry.orderId}
                    onClaimCreated={(claim, eventName, response) => addClaimToHistory(policy.id, claim, eventName, response)}
                  />
                )}
                <div className="grid gap-3 md:grid-cols-2">
                  <div className="rounded-2xl border border-white/80 bg-white/70 p-4">
                    <h4 className="text-sm font-extrabold text-slate-900">Детали полиса</h4>
                    <dl className="mt-3 space-y-2 text-xs sm:text-sm">
                      <div className="flex justify-between gap-3">
                        <dt className="font-semibold text-slate-500">Стоимость устройства</dt>
                        <dd className="text-right font-extrabold text-slate-900">{formatMoney(policy.productPrice)}</dd>
                      </div>
                      <div className="flex justify-between gap-3">
                        <dt className="font-semibold text-slate-500">Премия по предложению</dt>
                        <dd className="text-right font-extrabold text-[#3860BA]">{formatMoney(policy.insurancePrice)}</dd>
                      </div>
                      <div className="flex justify-between gap-3">
                        <dt className="font-semibold text-slate-500">Срок действия</dt>
                        <dd className="text-right font-extrabold text-slate-900">{expiryDate && !Number.isNaN(expiryDate.getTime()) ? `${Math.max(1, Math.round((expiryDate.getTime() - new Date(policy.createdAt).getTime()) / 86_400_000))} дней` : 'По условиям полиса'}</dd>
                      </div>
                      {policy.coverageAmount !== undefined && (
                        <div className="flex justify-between gap-3">
                          <dt className="font-semibold text-slate-500">Страховая сумма</dt>
                          <dd className="text-right font-extrabold text-slate-900">{formatMoney(policy.coverageAmount)}</dd>
                        </div>
                      )}
                      <div className="flex justify-between gap-3">
                        <dt className="font-semibold text-slate-500">Версия условий</dt>
                        <dd className="text-right font-extrabold text-slate-900">{policy.termsVersion || '—'}</dd>
                      </div>
                    </dl>
                  </div>

                  <PolicyCoverage productId={policy.productId} />
                </div>

                <div className="mt-3 rounded-2xl border border-white/80 bg-white/70 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-sm font-extrabold text-slate-900">Страховые случаи</h4>
                    <Badge tone="blue">{policyClaims.length}</Badge>
                  </div>
                  {policyClaims.length > 0 ? (
                    <div className="mt-3 space-y-3">
                      {policyClaims.map((claim) => (
                        <div key={claim.id}>
                          <VerdictCard claim={claim} />
                          <ClaimFeaturePanel
                            claim={claim}
                            productPrice={policy.productPrice}
                            onUpdated={(updatedClaim) => updateClaimInHistory(policy.id, updatedClaim)}
                          />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="mt-2 text-xs font-medium text-slate-500">По этому устройству страховые случаи ещё не регистрировались.</p>
                  )}
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      <div className="flex flex-col items-start justify-between gap-4 rounded-[26px] border border-[#D7E2FD] bg-[#E9EEFE] p-5 sm:flex-row sm:items-center sm:px-6">
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-white text-[#3860BA] shadow-sm">
            <ShieldCheck className="h-5 w-5" />
          </span>
          <div>
            <p className="font-extrabold text-slate-900">Новая техника?</p>
            <p className="mt-0.5 text-xs font-medium text-slate-600">Добавьте устройство и подключите защиту за пару шагов.</p>
          </div>
        </div>
        <Button onClick={onGoCatalog}>
          Добавить устройство <ArrowRight className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

function PolicyCoverage({ productId }: { productId: string }) {
  const [coverage, setCoverage] = useState<CoverageDto | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const summaries = useMemo(() => {
    if (coverage?.agent_summary?.length) return coverage.agent_summary;
    return coverage?.summary || [];
  }, [coverage]);

  useEffect(() => {
    let cancelled = false;
    getProductCoverage(productId)
      .then((result) => {
        if (!cancelled) setCoverage(result);
      })
      .catch((requestError: unknown) => {
        if (!cancelled) setError(getApiErrorMessage(requestError));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [productId]);

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-white/80 bg-white/70 p-4 text-xs font-semibold text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin text-[#6595FE]" /> Загружаем пункты правил…
      </div>
    );
  }
  if (error || !coverage) {
    return <p className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs font-semibold text-amber-900">{error || 'Условия пока недоступны.'}</p>;
  }

  return (
    <div className="rounded-2xl border border-white/80 bg-white/70 p-4">
      <h4 className="text-sm font-extrabold text-slate-900">Объяснение и условия</h4>
      <div className="mt-3 space-y-2">
        {summaries.map((summary, index) => (
          <p key={`${index}-${summary}`} className="rounded-xl bg-white/80 p-2.5 text-xs font-medium leading-relaxed text-slate-600">{summary}</p>
        ))}
      </div>
      <details className="mt-3 rounded-xl border border-[#D7E2FD] bg-white/80 p-3">
        <summary className="cursor-pointer text-xs font-extrabold text-[#3860BA]">
          Пункты правил и цитаты ({coverage.clauses.length}) · {coverage.terms_version}
        </summary>
        <div className="mt-3 space-y-2">
          {coverage.clauses.map((clause) => (
            <div key={clause.clause_id} className="rounded-xl bg-[#F5F7FF] p-3">
              <p className="text-[11px] font-extrabold text-[#3860BA]">
                {clause.citation || 'Условие полиса'}{clause.risk_code ? ` · ${labelRisk(clause.risk_code)}` : ''}
              </p>
              {typeof clause.payout_percent === 'number' && Number.isFinite(clause.payout_percent) && (
                <p className="mt-1 text-xs font-extrabold text-[#3860BA]">
                  Выплата: {formatPercent(clause.payout_percent)} от цены товара
                </p>
              )}
              <p className="mt-1 text-xs font-medium leading-relaxed text-slate-600">{clause.text || clause.clause_text || ''}</p>
            </div>
          ))}
        </div>
      </details>
    </div>
  );
}

function PolicyStatus({ active, status }: { active: boolean; status: string }) {
  if (!active) {
    return <Badge tone="slate" className="border border-white/80 bg-white/90 px-2.5 py-1.5">{status === 'failed' ? 'Не выпущен' : 'Завершён'}</Badge>;
  }

  return (
    <Badge tone="success" className="border border-white/80 bg-white/90 px-2.5 py-1.5">
      <span className="h-2 w-2 rounded-full bg-[#36A267]" /> Активен
    </Badge>
  );
}

function getPolicyExpiry(createdAt: string): Date | null {
  const startDate = new Date(createdAt);
  if (Number.isNaN(startDate.getTime())) return null;
  const expiryDate = new Date(startDate);
  expiryDate.setFullYear(expiryDate.getFullYear() + 1);
  return expiryDate;
}

function formatDate(date: Date): string {
  return formatIsoDate(date);
}

function getPolicyTheme(category: string) {
  if (category === 'Смартфон') {
    return {
      card: 'border-[#FFE2C4] bg-gradient-to-br from-[#FFFCF8] via-[#FFF8F0] to-[#FFEAD8]',
      icon: 'bg-[#FE8B2C] text-white',
      art: 'bg-[#FFF0DE]',
    };
  }
  if (category === 'Ноутбук') {
    return {
      card: 'border-[#D7E2FD] bg-gradient-to-br from-white via-[#F5F7FF] to-[#E9EEFE]',
      icon: 'bg-[#6595FE] text-white',
      art: 'bg-[#E9EEFE]',
    };
  }
  return {
    card: 'border-[#E1DDFB] bg-gradient-to-br from-white via-[#F9F8FF] to-[#EFEDFF]',
    icon: 'bg-[#3860BA] text-white',
    art: 'bg-[#ECEBFF]',
  };
}

export function VerdictCard({ claim }: { claim: Claim }) {
  const paid = claim.verdict === 'Выплата';
  return (
    <div
      className={cn(
        'rounded-[22px] border p-4',
        paid ? 'border-[#B9CCFB] bg-[#F2F6FF]' : 'border-red-200 bg-red-50/70',
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {paid ? <Banknote className="h-5 w-5 text-[#3860BA]" /> : <XCircle className="h-5 w-5 text-red-600" />}
          <p className="text-sm font-extrabold text-slate-900">{claim.eventName} — {claim.verdict}</p>
        </div>
        <p className={cn('text-lg font-extrabold', paid ? 'text-[#3860BA]' : 'text-red-600')}>
          {paid ? formatMoney(claim.payoutAmount) : '0 ₽'}
        </p>
      </div>
      <blockquote className="mt-2 flex gap-2 rounded-2xl border border-white/80 bg-white/85 p-3 text-xs font-medium leading-relaxed text-slate-600">
        <Quote className="h-4 w-4 shrink-0 text-[#6595FE]" />
        <span>{claim.quote}</span>
      </blockquote>
      <p className="mt-2 text-xs font-semibold text-slate-500">
        {formatIsoDateTime(claim.createdAt)}
        {paid && claim.payoutPercent !== undefined && claim.maxSum !== undefined
          && ` · ${formatPercent(claim.payoutPercent)} от цены, лимит ${formatMoney(claim.maxSum)}`}
      </p>
    </div>
  );
}
