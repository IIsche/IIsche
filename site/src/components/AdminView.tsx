import { useCallback, useEffect, useMemo, useState } from 'react';
import { Loader2, Send, ShieldAlert, Banknote, XCircle, FileCheck2, Trash2 } from 'lucide-react';
import type { Claim, Policy } from '@/types';
import { INSURANCE_EVENTS, formatMoney, computeVerdict } from '@/data';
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
    load();
  }, [load]);

  const stats = useMemo(() => {
    const payouts = claims.filter((c) => c.verdict === 'Выплата');
    const refusals = claims.filter((c) => c.verdict === 'Отказ');
    const totalPaid = payouts.reduce((s, c) => s + c.payoutAmount, 0);
    return { totalPolicies: policies.length, totalClaims: claims.length, totalPaid, payouts: payouts.length, refusals: refusals.length };
  }, [policies, claims]);

  async function submitClaim() {
    if (!policyId) {
      push('Выберите полис', 'Сначала оформите полис в корзине.');
      return;
    }
    setSending(true);
    try {
      // Имитируем задержку
      await new Promise((resolve) => setTimeout(resolve, 600));

      const event = INSURANCE_EVENTS.find((e) => e.code === eventCode)!;
      const policy = policies.find((p) => p.id === policyId)!;
      
      const { verdict, payoutAmount } = computeVerdict(event, policy.productPrice);

      const newClaim = {
        id: crypto.randomUUID(),
        policyId: policy.id,
        eventCode: event.code,
        eventName: event.name,
        isCovered: event.isCovered,
        quote: event.quote,
        payoutPercent: event.payoutPercent,
        maxSum: event.maxSum,
        verdict: verdict,
        payoutAmount: payoutAmount,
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
    const updated = existing.filter((p: Policy) => p.id !== id);
    localStorage.setItem('strahovka-policies', JSON.stringify(updated));
    push('Полис удалён');
    await load();
  }

  if (loading) {
    return (
      <Card className="flex items-center justify-center gap-2 px-6 py-16 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin" /> Загружаем админ-панель…
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-xl font-extrabold tracking-tight text-slate-900">Админ-панель</h2>
        <Badge tone="amber">Демо-режим</Badge>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Полисов оформлено', value: String(stats.totalPolicies), icon: FileCheck2 },
          { label: 'Случаев зарегистрировано', value: String(stats.totalClaims), icon: ShieldAlert },
          { label: 'Выплат одобрено', value: String(stats.payouts), icon: Banknote },
          { label: 'Сумма выплат', value: formatMoney(stats.totalPaid), icon: Banknote },
        ].map((s) => {
          const Icon = s.icon;
          return (
            <Card key={s.label} className="p-4">
              <Icon className="h-5 w-5 text-emerald-600" />
              <p className="mt-2 text-xl font-extrabold text-slate-900">{s.value}</p>
              <p className="text-xs text-slate-500">{s.label}</p>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-5 lg:grid-cols-[420px_1fr]">
        {/* Register claim */}
        <Card className="h-fit p-5">
          <h3 className="font-bold text-slate-900">Регистрация страхового случая</h3>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Выберите полис и событие из базы правил — система автоматически выдаст вердикт с цитатой и суммой.
          </p>

          <label className="mt-4 block text-xs font-semibold text-slate-600">Полис</label>
          <select
            value={policyId}
            onChange={(e) => setPolicyId(e.target.value)}
            className="mt-1.5 h-11 w-full rounded-2xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20"
          >
            {policies.length === 0 && <option value="">Нет полисов — оформите в корзине</option>}
            {policies.map((p) => (
              <option key={p.id} value={p.id}>
                {p.productName} · {formatMoney(p.productPrice)} · № {p.id.slice(0, 8).toUpperCase()}
              </option>
            ))}
          </select>

          <label className="mt-4 block text-xs font-semibold text-slate-600">Событие (база правил)</label>
          <div className="mt-1.5 space-y-1.5">
            {INSURANCE_EVENTS.map((e) => (
              <button
                key={e.code}
                onClick={() => setEventCode(e.code)}
                className={
                  eventCode === e.code
                    ? 'flex w-full items-center justify-between gap-2 rounded-2xl border-2 border-emerald-600 bg-emerald-50 px-3 py-2.5 text-left'
                    : 'flex w-full items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white px-3 py-2.5 text-left hover:border-slate-300'
                }
              >
                <span className="text-sm font-semibold text-slate-800">{e.name}</span>
                <Badge tone={e.isCovered ? 'emerald' : 'red'}>{e.isCovered ? 'Покрывается' : 'Исключение'}</Badge>
              </button>
            ))}
          </div>

          <Button className="mt-4 w-full" onClick={submitClaim} disabled={sending || policies.length === 0}>
            {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Выдать вердикт
          </Button>

          {lastClaim && (
            <div className="mt-4">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Последний вердикт</p>
              <VerdictCard claim={lastClaim} />
            </div>
          )}
        </Card>

        {/* Tables */}
        <div className="space-y-5">
          <Card className="overflow-hidden">
            <div className="border-b border-slate-100 px-5 py-4">
              <h3 className="font-bold text-slate-900">Полисы ({policies.length})</h3>
            </div>
            {policies.length === 0 ? (
              <p className="px-5 py-8 text-sm text-slate-500">Полисов пока нет. Оформите первый в корзине.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-left text-xs uppercase tracking-wide text-slate-400">
                      <th className="px-5 py-3 font-semibold">Товар</th>
                      <th className="px-3 py-3 font-semibold">Цена</th>
                      <th className="px-3 py-3 font-semibold">Полис</th>
                      <th className="px-3 py-3 font-semibold">Дата</th>
                      <th className="px-5 py-3" />
                    </tr>
                  </thead>
                  <tbody>
                    {policies.map((p) => (
                      <tr key={p.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                        <td className="px-5 py-3 font-semibold text-slate-800">{p.productName}</td>
                        <td className="px-3 py-3 text-slate-600">{formatMoney(p.productPrice)}</td>
                        <td className="px-3 py-3 font-semibold text-emerald-700">{formatMoney(p.insurancePrice)}</td>
                        <td className="px-3 py-3 text-slate-500">{new Date(p.createdAt).toLocaleDateString('ru-RU')}</td>
                        <td className="px-5 py-3 text-right">
                          <button
                            onClick={() => deletePolicy(p.id)}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-full text-slate-400 hover:bg-red-50 hover:text-red-600"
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
            <div className="border-b border-slate-100 px-5 py-4">
              <h3 className="font-bold text-slate-900">Журнал страховых случаев ({claims.length})</h3>
            </div>
            {claims.length === 0 ? (
              <p className="px-5 py-8 text-sm text-slate-500">Случаев пока нет. Зарегистрируйте первый слева.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-left text-xs uppercase tracking-wide text-slate-400">
                      <th className="px-5 py-3 font-semibold">Событие</th>
                      <th className="px-3 py-3 font-semibold">Вердикт</th>
                      <th className="px-3 py-3 font-semibold">Сумма</th>
                      <th className="px-5 py-3 font-semibold">Цитата из правил</th>
                    </tr>
                  </thead>
                  <tbody>
                    {claims.map((c) => (
                      <tr key={c.id} className="border-b border-slate-50 align-top last:border-0 hover:bg-slate-50/60">
                        <td className="px-5 py-3 font-semibold text-slate-800">{c.eventName}</td>
                        <td className="px-3 py-3">
                          <Badge tone={c.verdict === 'Выплата' ? 'emerald' : 'red'}>
                            {c.verdict === 'Выплата' ? <Banknote className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                            {c.verdict}
                          </Badge>
                        </td>
                        <td className="px-3 py-3 font-bold text-slate-900">{formatMoney(c.payoutAmount)}</td>
                        <td className="px-5 py-3 text-xs leading-relaxed text-slate-500">{c.quote}</td>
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
          title="Сначала нужен полис"
          text="Админ-панель работает с реальными полисами из базы данных. Оформите полис в корзине — он сразу появится здесь."
        />
      )}
    </div>
  );
}