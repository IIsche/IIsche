import { useCallback, useEffect, useMemo, useState } from 'react';
import { Banknote, FileCheck2, Loader2, Send, ShieldAlert, XCircle } from 'lucide-react';
import type { Claim, Policy } from '@/types';
import { formatMoney } from '@/data';
import {
  createDemoClaim,
  getApiErrorMessage,
  getProductCoverage,
  labelRisk,
  type CoverageClauseDto,
  type CoverageDto,
} from '@/api/shopApi';
import { refreshOrderHistory, saveDemoClaim, toUiClaim, toUiPolicy } from '@/api/orderHistory';
import { Badge, Button, Card, EmptyState } from './ui';
import { VerdictCard } from './PoliciesView';
import { ClaimFeaturePanel } from './ClaimFeatures';
import { useToast } from '@/store';

export function AdminView() {
  const { push } = useToast();
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [loading, setLoading] = useState(true);
  const [policyId, setPolicyId] = useState('');
  const [eventCode, setEventCode] = useState('');
  const [coverage, setCoverage] = useState<CoverageDto | null>(null);
  const [coverageProductId, setCoverageProductId] = useState<string | null>(null);
  const [coverageError, setCoverageError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [lastClaim, setLastClaim] = useState<Claim | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    const entries = await refreshOrderHistory();
    const mappedPolicies = entries.map(toUiPolicy);
    const mappedClaims = entries.flatMap((entry) =>
      entry.claims.map(({ eventName, response, uiClaim }) => uiClaim || toUiClaim(entry.policyId, eventName, response)),
    );
    setPolicies(mappedPolicies);
    setClaims(mappedClaims);
    setPolicyId((current) => current && mappedPolicies.some((policy) => policy.id === current)
      ? current
      : mappedPolicies[0]?.id || '');
    setLoading(false);
  }, []);

  useEffect(() => {
    // Load saved checkout IDs and refresh their policy statuses from the Shop API.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const selectedPolicy = policies.find((policy) => policy.id === policyId);

  useEffect(() => {
    const productId = selectedPolicy?.productId;
    if (!productId) return;

    let cancelled = false;
    getProductCoverage(productId)
      .then((result) => {
        if (cancelled) return;
        setCoverage(result);
        setCoverageProductId(productId);
        setCoverageError(null);
        const clauses = result.clauses.filter((clause) => clause.risk_code);
        setEventCode((current) => clauses.some((clause) => clause.risk_code === current)
          ? current
          : clauses[0]?.risk_code || '');
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setCoverageProductId(productId);
          setCoverageError(getApiErrorMessage(error));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selectedPolicy?.productId]);

  const currentCoverage = selectedPolicy?.productId === coverageProductId ? coverage : null;
  const coverageErrorForPolicy = selectedPolicy?.productId === coverageProductId ? coverageError : null;
  const coverageLoading = Boolean(selectedPolicy?.productId && selectedPolicy.productId !== coverageProductId);
  const riskClauses = useMemo(
    () => currentCoverage?.clauses.filter((clause) => Boolean(clause.risk_code)) || [],
    [currentCoverage],
  );

  const stats = useMemo(() => {
    const payouts = claims.filter((claim) => claim.verdict === 'Выплата');
    const refusals = claims.filter((claim) => claim.verdict === 'Отказ');
    const totalPaid = payouts.reduce((sum, claim) => sum + claim.payoutAmount, 0);
    return {
      totalPolicies: policies.length,
      totalClaims: claims.length,
      totalPaid,
      payouts: payouts.length,
      refusals: refusals.length,
    };
  }, [policies, claims]);

  async function submitClaim() {
    if (!selectedPolicy) {
      push('Выберите полис', 'Сначала оформите полис в корзине.');
      return;
    }
    if (!eventCode) {
      push('Выберите событие', 'События загружаются из условий полиса.');
      return;
    }

    const clause = riskClauses.find((candidate) => candidate.risk_code === eventCode);
    if (!clause) {
      push('Условия недоступны', 'Повторите загрузку правил и попробуйте снова.');
      return;
    }

    const eventName = labelRisk(eventCode);
    setSending(true);
    try {
      const response = await createDemoClaim({
        order_id: selectedPolicy.orderId,
        risk_code: eventCode,
        damage_amount: String(selectedPolicy.productPrice),
        description: `Демонстрационное заявление: ${eventName}.`,
      });
      const claim = toUiClaim(selectedPolicy.id, eventName, response);
      const citation = clause.citation || response.citation || '';
      const text = clause.text || clause.clause_text || response.claim.clause_text || '';
      const claimWithContractQuote = {
        ...claim,
        quote: [citation, text && !text.includes(citation) ? text : ''].filter(Boolean).join(': ')
          || 'Ссылка на пункт условий не возвращена.',
        clauseId: response.clause_id || response.claim.clause_id || clause.clause_id,
      };

      saveDemoClaim(selectedPolicy.id, eventName, response, claimWithContractQuote);
      setLastClaim(claimWithContractQuote);
      setClaims((existing) => [claimWithContractQuote, ...existing]);
      push(claimWithContractQuote.verdict === 'Выплата' ? 'Вердикт: выплата' : 'Вердикт: отказ', eventName);
      await load();
    } catch (error) {
      push('Не удалось зарегистрировать случай', getApiErrorMessage(error));
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <Card className="flex items-center justify-center gap-2 px-6 py-16 text-sm font-semibold text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-[#6595FE]" /> Загружаем админ-панель…
      </Card>
    );
  }

  const statCards = [
    { label: 'Полисов оформлено', value: String(stats.totalPolicies), icon: FileCheck2 },
    { label: 'Случаев зарегистрировано', value: String(stats.totalClaims), icon: ShieldAlert },
    { label: 'Выплат одобрено', value: String(stats.payouts), icon: Banknote },
    { label: 'Сумма выплат', value: formatMoney(stats.totalPaid), icon: Banknote },
  ];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.16em] text-[#3860BA]">Инструменты команды</p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-slate-900 sm:text-[30px]">Админ-панель</h1>
        </div>
        <Badge tone="amber" className="px-3 py-1.5">Демо-режим</Badge>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {statCards.map((stat) => {
          const Icon = stat.icon;
          return (
            <Card key={stat.label} className="p-4 sm:p-5">
              <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#E9EEFE] text-[#3860BA]">
                <Icon className="h-5 w-5" />
              </span>
              <p className="mt-3 text-xl font-extrabold text-slate-900">{stat.value}</p>
              <p className="mt-0.5 text-xs font-semibold leading-relaxed text-slate-500">{stat.label}</p>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-5 lg:grid-cols-[420px_1fr]">
        <Card className="h-fit p-5 sm:p-6">
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-[#FFEAD8] text-[#B95613]">
              <ShieldAlert className="h-5 w-5" />
            </span>
            <div>
              <h2 className="font-extrabold text-slate-900">Регистрация страхового случая</h2>
              <p className="mt-1 text-xs font-medium leading-relaxed text-slate-500">
                Выберите событие из условий полиса — магазин вернёт решение, сумму и ссылку на пункт правил.
              </p>
            </div>
          </div>

          <label className="mt-5 block text-xs font-extrabold text-slate-600">Полис</label>
          <select
            value={policyId}
            onChange={(event) => setPolicyId(event.target.value)}
            className="mt-1.5 h-11 w-full rounded-2xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-800 outline-none focus:border-[#6595FE] focus:ring-2 focus:ring-[#6595FE]/20"
          >
            {policies.length === 0 && <option value="">Нет полисов — оформите в корзине</option>}
            {policies.map((policy) => (
              <option key={policy.id} value={policy.id}>
                {policy.productName} · {formatMoney(policy.productPrice)} · № {policy.policyNumber || policy.id.slice(0, 8).toUpperCase()}
              </option>
            ))}
          </select>

          <p className="mt-4 text-xs font-extrabold text-slate-600">Событие из условий полиса</p>
          <div className="mt-1.5 space-y-1.5">
            {coverageLoading && (
              <div className="flex items-center gap-2 rounded-2xl bg-[#F5F7FF] px-3 py-3 text-xs font-semibold text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin text-[#6595FE]" /> Загружаем правила…
              </div>
            )}
            {coverageErrorForPolicy && <p className="rounded-2xl bg-amber-50 px-3 py-3 text-xs font-semibold text-amber-900">{coverageErrorForPolicy}</p>}
            {!coverageLoading && !coverageErrorForPolicy && riskClauses.map((clause: CoverageClauseDto) => (
              <button
                key={clause.clause_id}
                onClick={() => clause.risk_code && setEventCode(clause.risk_code)}
                aria-pressed={eventCode === clause.risk_code}
                className={
                  eventCode === clause.risk_code
                    ? 'flex w-full items-center justify-between gap-2 rounded-2xl border-2 border-[#6595FE] bg-[#F2F6FF] px-3 py-2.5 text-left'
                    : 'flex w-full items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white px-3 py-2.5 text-left transition-colors hover:border-[#B9CCFB] hover:bg-[#FAFBFF]'
                }
              >
                <span>
                  <span className="block text-sm font-bold text-slate-800">{clause.risk_code ? labelRisk(clause.risk_code) : 'Условие полиса'}</span>
                  <span className="mt-0.5 block text-[11px] font-semibold text-slate-500">{clause.citation || 'Условие полиса'}</span>
                </span>
                <Badge tone={clause.type === 'exclusion' ? 'red' : 'blue'}>{clause.type === 'exclusion' ? 'Исключение' : 'Покрытие'}</Badge>
              </button>
            ))}
            {!coverageLoading && !coverageErrorForPolicy && currentCoverage && riskClauses.length === 0 && (
              <p className="rounded-2xl bg-[#F5F7FF] px-3 py-3 text-xs font-semibold text-slate-500">В ответе магазина нет событий для выбора.</p>
            )}
          </div>

          <Button className="mt-4 w-full" onClick={() => void submitClaim()} disabled={sending || coverageLoading || !selectedPolicy || selectedPolicy.status !== 'active' || !eventCode}>
            {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Выдать вердикт
          </Button>
          {selectedPolicy && selectedPolicy.status !== 'active' && (
            <p className="mt-2 text-xs font-semibold text-slate-500">Для регистрации заявления нужен действующий выпущенный полис.</p>
          )}

          {lastClaim && (
            <div className="mt-4">
              <p className="mb-2 text-xs font-extrabold uppercase tracking-wide text-slate-400">Последний вердикт</p>
              <VerdictCard claim={lastClaim} />
              <ClaimFeaturePanel
                claim={lastClaim}
                productPrice={selectedPolicy?.productPrice ?? 0}
                onUpdated={(updatedClaim) => {
                  setLastClaim(updatedClaim);
                  setClaims((current) => current.map((claim) => claim.id === updatedClaim.id ? updatedClaim : claim));
                }}
              />
            </div>
          )}
        </Card>

        <div className="space-y-5">
          <Card className="overflow-hidden">
            <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
              <h2 className="font-extrabold text-slate-900">Полисы</h2>
              <Badge tone="blue">{policies.length}</Badge>
            </div>
            {policies.length === 0 ? (
              <p className="px-5 py-8 text-sm font-medium text-slate-500">Полисов пока нет. Оформите первый в корзине.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 bg-[#F8F9FE] text-left text-[11px] uppercase tracking-wide text-slate-400">
                      <th className="px-5 py-3 font-extrabold">Товар</th>
                      <th className="px-3 py-3 font-extrabold">Цена</th>
                      <th className="px-3 py-3 font-extrabold">Премия</th>
                      <th className="px-3 py-3 font-extrabold">Статус</th>
                    </tr>
                  </thead>
                  <tbody>
                    {policies.map((policy) => (
                      <tr key={policy.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                        <td className="px-5 py-3 font-bold text-slate-800">{policy.productName}</td>
                        <td className="px-3 py-3 font-semibold text-slate-600">{formatMoney(policy.productPrice)}</td>
                        <td className="px-3 py-3 font-extrabold text-[#3860BA]">{formatMoney(policy.insurancePrice)}</td>
                        <td className="px-3 py-3 text-xs font-semibold text-slate-500">{policy.status === 'active' ? 'Активен' : policy.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card className="overflow-hidden">
            <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
              <h2 className="font-extrabold text-slate-900">Журнал страховых случаев</h2>
              <Badge tone="blue">{claims.length}</Badge>
            </div>
            {claims.length === 0 ? (
              <p className="px-5 py-8 text-sm font-medium text-slate-500">Случаев пока нет. Зарегистрируйте первый слева.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 bg-[#F8F9FE] text-left text-[11px] uppercase tracking-wide text-slate-400">
                      <th className="px-5 py-3 font-extrabold">Событие</th>
                      <th className="px-3 py-3 font-extrabold">Вердикт</th>
                      <th className="px-3 py-3 font-extrabold">Сумма</th>
                      <th className="px-5 py-3 font-extrabold">Цитата из правил</th>
                    </tr>
                  </thead>
                  <tbody>
                    {claims.map((claim) => (
                      <tr key={claim.id} className="border-b border-slate-50 align-top last:border-0 hover:bg-slate-50/60">
                        <td className="px-5 py-3 font-bold text-slate-800">{claim.eventName}</td>
                        <td className="px-3 py-3">
                          <Badge tone={claim.verdict === 'Выплата' ? 'blue' : 'red'}>
                            {claim.verdict === 'Выплата' ? <Banknote className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                            {claim.verdict}
                          </Badge>
                        </td>
                        <td className="px-3 py-3 font-extrabold text-slate-900">{formatMoney(claim.payoutAmount)}</td>
                        <td className="px-5 py-3 text-xs font-medium leading-relaxed text-slate-500">{claim.quote}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      </div>

      {policies.length === 0 && (
        <EmptyState
          eyebrow="Нет данных"
          title="Сначала нужен полис"
          text="Админ-панель показывает полисы и заявления, сохранённые после checkout в этом браузере."
          image="/images/fox-thinking.png"
          imageAlt="Лисёнок-ассистент подсказывает следующий шаг"
        />
      )}
    </div>
  );
}
