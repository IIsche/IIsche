import { useCallback, useEffect, useMemo, useState } from 'react';
import { Banknote, FileCheck2, Loader2, Send, ShieldAlert, Trash2, XCircle } from 'lucide-react';
import type { Claim, Policy } from '@/types';
import { computeVerdict, formatMoney, INSURANCE_EVENTS } from '@/data';
import { Badge, Button, Card, EmptyState } from './ui';
import { VerdictCard } from './PoliciesView';
import { useToast } from '@/store';

export function AdminView() {
  const { push } = useToast();
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [loading, setLoading] = useState(true);
  const [policyId, setPolicyId] = useState('');
  const [eventCode, setEventCode] = useState(INSURANCE_EVENTS[0].code);
  const [sending, setSending] = useState(false);
  const [lastClaim, setLastClaim] = useState<Claim | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const savedPolicies = JSON.parse(localStorage.getItem('strahovka-policies') || '[]');
      const savedClaims = JSON.parse(localStorage.getItem('strahovka-claims') || '[]');
      setPolicies(savedPolicies);
      setClaims(savedClaims);
      if (savedPolicies?.[0] && !policyId) setPolicyId(savedPolicies[0].id);
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // Load persisted policies and claims when this view becomes active.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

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
    if (!policyId) {
      push('Выберите полис', 'Сначала оформите полис в корзине.');
      return;
    }

    setSending(true);
    try {
      await new Promise((resolve) => setTimeout(resolve, 600));
      const event = INSURANCE_EVENTS.find((candidate) => candidate.code === eventCode)!;
      const policy = policies.find((candidate) => candidate.id === policyId)!;
      const { verdict, payoutAmount } = computeVerdict(event, policy.productPrice);

      const newClaim: Claim = {
        id: crypto.randomUUID(),
        policyId: policy.id,
        eventCode: event.code,
        eventName: event.name,
        isCovered: event.isCovered,
        quote: event.quote,
        payoutPercent: event.payoutPercent,
        maxSum: event.maxSum,
        verdict,
        payoutAmount,
        createdAt: new Date().toISOString(),
      };

      const existingClaims = JSON.parse(localStorage.getItem('strahovka-claims') || '[]');
      localStorage.setItem('strahovka-claims', JSON.stringify([newClaim, ...existingClaims]));
      setLastClaim(newClaim);
      push(verdict === 'Выплата' ? 'Вердикт: Выплата' : 'Вердикт: Отказ', event.name);
      await load();
    } catch {
      push('Не удалось зарегистрировать случай', 'Проверьте данные и попробуйте снова.');
    } finally {
      setSending(false);
    }
  }

  async function deletePolicy(id: string) {
    const existing = JSON.parse(localStorage.getItem('strahovka-policies') || '[]');
    const updated = existing.filter((policy: Policy) => policy.id !== id);
    localStorage.setItem('strahovka-policies', JSON.stringify(updated));
    push('Полис удалён');
    await load();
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
                Выберите полис и событие из базы правил — система рассчитает выплату и приложит обязательную цитату.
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
                {policy.productName} · {formatMoney(policy.productPrice)} · № {policy.id.slice(0, 8).toUpperCase()}
              </option>
            ))}
          </select>

          <p className="mt-4 text-xs font-extrabold text-slate-600">Событие из базы правил</p>
          <div className="mt-1.5 space-y-1.5">
            {INSURANCE_EVENTS.map((event) => (
              <button
                key={event.code}
                onClick={() => setEventCode(event.code)}
                aria-pressed={eventCode === event.code}
                className={
                  eventCode === event.code
                    ? 'flex w-full items-center justify-between gap-2 rounded-2xl border-2 border-[#6595FE] bg-[#F2F6FF] px-3 py-2.5 text-left'
                    : 'flex w-full items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white px-3 py-2.5 text-left transition-colors hover:border-[#B9CCFB] hover:bg-[#FAFBFF]'
                }
              >
                <span className="text-sm font-bold text-slate-800">{event.name}</span>
                <Badge tone={event.isCovered ? 'blue' : 'red'}>{event.isCovered ? 'Покрывается' : 'Исключение'}</Badge>
              </button>
            ))}
          </div>

          <Button className="mt-4 w-full" onClick={submitClaim} disabled={sending || policies.length === 0}>
            {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Выдать вердикт
          </Button>

          {lastClaim && (
            <div className="mt-4">
              <p className="mb-2 text-xs font-extrabold uppercase tracking-wide text-slate-400">Последний вердикт</p>
              <VerdictCard claim={lastClaim} />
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
                      <th className="px-3 py-3 font-extrabold">Полис</th>
                      <th className="px-3 py-3 font-extrabold">Дата</th>
                      <th className="px-5 py-3" />
                    </tr>
                  </thead>
                  <tbody>
                    {policies.map((policy) => (
                      <tr key={policy.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                        <td className="px-5 py-3 font-bold text-slate-800">{policy.productName}</td>
                        <td className="px-3 py-3 font-semibold text-slate-600">{formatMoney(policy.productPrice)}</td>
                        <td className="px-3 py-3 font-extrabold text-[#3860BA]">{formatMoney(policy.insurancePrice)}</td>
                        <td className="px-3 py-3 font-medium text-slate-500">{new Date(policy.createdAt).toLocaleDateString('ru-RU')}</td>
                        <td className="px-5 py-3 text-right">
                          <button
                            onClick={() => deletePolicy(policy.id)}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-full text-slate-400 transition-colors hover:bg-red-50 hover:text-red-600"
                            aria-label="Удалить полис"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </td>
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
          text="Админ-панель работает с полисами из локальной демо-базы. Оформите первый полис в корзине — он сразу появится здесь."
          image="/images/fox-thinking.png"
          imageAlt="Лисёнок-ассистент подсказывает следующий шаг"
        />
      )}
    </div>
  );
}
