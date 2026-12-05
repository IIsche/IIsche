import { useCallback, useEffect, useState } from 'react';
import { FileCheck2, ShieldCheck, Quote, Banknote, XCircle, Loader2 } from 'lucide-react';
import type { Claim, Policy } from '@/types';
import { formatMoney } from '@/data';
import { Badge, Card, EmptyState } from './ui';
import { cn } from './ui';

export function PoliciesView({ onGoCatalog }: { onGoCatalog: () => void }) {
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      // Читаем из localStorage
      const savedPolicies = JSON.parse(localStorage.getItem('strahovka-policies') || '[]');
      const savedClaims = JSON.parse(localStorage.getItem('strahovka-claims') || '[]');
      setPolicies(savedPolicies);
      setClaims(savedClaims);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <Card className="flex items-center justify-center gap-2 px-6 py-16 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin" /> Загружаем полисы…
      </Card>
    );
  }

  if (policies.length === 0) {
    return (
      <EmptyState
        title="У вас пока нет полисов"
        text="Добавьте товар в корзину, отметьте «Защитить покупку» и оформите полис в один клик."
        action={
          <button
            onClick={onGoCatalog}
            className="inline-flex h-11 items-center gap-2 rounded-2xl bg-emerald-600 px-5 text-sm font-semibold text-white hover:bg-emerald-700"
          >
            <ShieldCheck className="h-4 w-4" /> В каталог
          </button>
        }
      />
    );
  }

  const claimsByPolicy = new Map<string, Claim[]>();
  claims.forEach((c) => {
    const list = claimsByPolicy.get(c.policyId) ?? [];
    list.push(c);
    claimsByPolicy.set(c.policyId, list);
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <h2 className="text-xl font-extrabold tracking-tight text-slate-900">Мои полисы</h2>
        <Badge tone="emerald">{policies.length} активных</Badge>
      </div>

      {policies.map((p) => {
        const policyClaims = claimsByPolicy.get(p.id) ?? [];
        return (
          <Card key={p.id} className="p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-100 text-emerald-700">
                  <FileCheck2 className="h-5 w-5" />
                </span>
                <div>
                  <p className="font-bold text-slate-900">{p.productName}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Полис № {p.id.slice(0, 8).toUpperCase()} · оформлен {new Date(p.createdAt).toLocaleDateString('ru-RU')} · кол-во {p.quantity}
                  </p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-sm text-slate-500">Устройство: {formatMoney(p.productPrice)}</p>
                <p className="text-sm font-bold text-emerald-700">Полис: {formatMoney(p.insurancePrice)}</p>
              </div>
            </div>

            {policyClaims.length > 0 && (
              <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
                {policyClaims.map((c) => (
                  <VerdictCard key={c.id} claim={c} />
                ))}
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}

export function VerdictCard({ claim }: { claim: Claim }) {
  const paid = claim.verdict === 'Выплата';
  return (
    <div
      className={cn(
        'rounded-2xl border p-4',
        paid ? 'border-emerald-200 bg-emerald-50/70' : 'border-red-200 bg-red-50/70',
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {paid ? (
            <Banknote className="h-5 w-5 text-emerald-700" />
          ) : (
            <XCircle className="h-5 w-5 text-red-600" />
          )}
          <p className="text-sm font-bold text-slate-900">
            {claim.eventName} — {claim.verdict}
          </p>
        </div>
        <p className={cn('text-lg font-extrabold', paid ? 'text-emerald-700' : 'text-red-600')}>
          {paid ? formatMoney(claim.payoutAmount) : '0 ₽'}
        </p>
      </div>
      <blockquote className="mt-2 flex gap-2 rounded-xl bg-white/80 p-3 text-xs leading-relaxed text-slate-600">
        <Quote className="h-4 w-4 shrink-0 text-slate-400" />
        <span>{claim.quote}</span>
      </blockquote>
      <p className="mt-2 text-xs text-slate-500">
        {new Date(claim.createdAt).toLocaleString('ru-RU')}
        {paid && ` · ${claim.payoutPercent}% от цены, лимит ${formatMoney(claim.maxSum)}`}
      </p>
    </div>
  );
}