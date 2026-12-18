import { useEffect, useMemo, useRef, useState } from 'react';
import { CheckCircle2, Loader2, Send, ShieldCheck, Sparkles } from 'lucide-react';
import { formatPercent } from '@/data';
import type { Product } from '@/types';
import { getApiErrorMessage, getProductCoverage, labelRisk, type CoverageDto } from '@/api/shopApi';
import { useToast } from '@/store';
import { Badge, Button, Checkbox, Dialog } from './ui';

export function InsuranceWidget({
  product,
  hasInsurance,
  onToggle,
  onBuy,
  buying,
}: {
  product: Product;
  hasInsurance: boolean;
  onToggle: (value: boolean) => void;
  onBuy: () => void | Promise<void>;
  buying: boolean;
}) {
  const { push } = useToast();
  const [askOpen, setAskOpen] = useState(false);
  const [coverage, setCoverage] = useState<CoverageDto | null>(null);
  const [coverageLoading, setCoverageLoading] = useState(false);
  const [coverageError, setCoverageError] = useState<string | null>(null);
  const coverageRequestId = useRef(0);

  useEffect(() => () => {
    coverageRequestId.current += 1;
  }, []);

  async function loadCoverage() {
    const requestId = coverageRequestId.current + 1;
    coverageRequestId.current = requestId;
    setCoverage(null);
    setCoverageError(null);
    setCoverageLoading(true);
    try {
      const result = await getProductCoverage(product.id);
      if (coverageRequestId.current === requestId) setCoverage(result);
    } catch (error) {
      if (coverageRequestId.current === requestId) setCoverageError(getApiErrorMessage(error));
    } finally {
      if (coverageRequestId.current === requestId) setCoverageLoading(false);
    }
  }

  function openAssistant() {
    setAskOpen(true);
    void loadCoverage();
  }

  const summaries = useMemo(() => {
    if (coverage?.agent_summary?.length) return coverage.agent_summary;
    return coverage?.summary || [];
  }, [coverage]);

  function startCheckout() {
    if (!hasInsurance) onToggle(true);
    void Promise.resolve()
      .then(onBuy)
      .catch((error: unknown) => push('Не удалось оформить полис', getApiErrorMessage(error)));
  }

  return (
    <div
      className={
        hasInsurance
          ? 'rounded-[22px] border-2 border-[#6595FE] bg-[#E9EEFE]/70 p-4'
          : 'rounded-[22px] border border-[#D7E2FD] bg-gradient-to-br from-[#F5F7FF] to-white p-4'
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-2xl bg-[#E9EEFE]">
            <img src="/images/fox-thinking.png" alt="" className="h-10 w-10 object-contain" loading="lazy" />
          </span>
          <div>
            <p className="text-sm font-extrabold text-slate-900">Защитить покупку</p>
            <p className="text-xs font-medium text-slate-500">Премия рассчитывается магазином</p>
          </div>
        </div>
        <Badge tone="blue"><Sparkles className="h-3 w-3" /> AI-советник</Badge>
      </div>

      <div className="mt-4 rounded-2xl bg-white/80 p-3.5">
        <Checkbox
          checked={hasInsurance}
          onChange={onToggle}
          label={hasInsurance ? 'Защита выбрана для этой покупки' : 'Добавить страхование'}
          hint="Точная премия появится в предложении магазина перед оформлением."
        />
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" onClick={openAssistant}>
          <Sparkles className="h-4 w-4" />
          Почему это выгодно?
        </Button>
        {hasInsurance && (
          <Button size="sm" onClick={startCheckout} disabled={buying}>
            {buying ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Оформить полис
          </Button>
        )}
      </div>

      <Dialog open={askOpen} onClose={() => setAskOpen(false)} title="Понятно о защите покупки">
        <AssistantBody
          productName={product.name}
          coverage={coverage}
          summaries={summaries}
          loading={coverageLoading}
          error={coverageError}
          hasInsurance={hasInsurance}
          buying={buying}
          coverageDays={coverage?.coverage_period_days}
          onRetry={() => void loadCoverage()}
          onBuy={startCheckout}
        />
      </Dialog>
    </div>
  );
}

function AssistantBody({
  productName,
  coverage,
  summaries,
  loading,
  error,
  hasInsurance,
  buying,
  coverageDays,
  onRetry,
  onBuy,
}: {
  productName: string;
  coverage: CoverageDto | null;
  summaries: string[];
  loading: boolean;
  error: string | null;
  hasInsurance: boolean;
  buying: boolean;
  coverageDays?: number;
  onRetry: () => void;
  onBuy: () => void;
}) {
  const [visible, setVisible] = useState(0);
  const [typing, setTyping] = useState(false);

  useEffect(() => {
    const timers: ReturnType<typeof setTimeout>[] = [];
    timers.push(setTimeout(() => {
      setVisible(0);
      setTyping(!loading && !error && summaries.length > 0);
    }, 0));
    if (!loading && !error) {
      summaries.forEach((_, index) => {
        timers.push(setTimeout(() => setVisible(index + 1), 500 * (index + 1)));
      });
      timers.push(setTimeout(() => setTyping(false), 500 * summaries.length + 250));
    }
    return () => timers.forEach(clearTimeout);
  }, [summaries, loading, error]);

  return (
    <div>
      <div className="flex items-center gap-3 rounded-[22px] bg-[#E9EEFE] p-3.5">
        <span className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-2xl bg-white">
          <img src="/images/fox-thinking.png" alt="Лисёнок-ассистент думает над условиями" className="h-14 w-14 object-contain" />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-extrabold text-slate-900">Ассистент ЛисПолиса</p>
          <p className="mt-0.5 text-xs font-semibold text-slate-500">Объяснение по данным магазина</p>
        </div>
        <Badge tone="blue" className="ml-auto max-w-[150px] truncate">{productName}</Badge>
      </div>

      <div className="mt-4 space-y-3">
        {loading && (
          <div className="flex items-center gap-2 rounded-2xl border border-slate-100 bg-white p-4 text-sm font-semibold text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin text-[#6595FE]" /> Загружаем объяснение и условия…
          </div>
        )}
        {error && (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
            <p className="text-sm font-semibold text-amber-900">{error}</p>
            <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>Повторить запрос</Button>
          </div>
        )}
        {!loading && !error && summaries.slice(0, visible).map((summary, index) => (
          <div key={`${index}-${summary}`} className="flex gap-3 rounded-2xl border border-slate-100 bg-white p-3.5 shadow-[0_4px_14px_rgba(17,35,83,0.04)]">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#3860BA] text-xs font-extrabold text-white">
              {index + 1}
            </span>
            <p className="text-sm font-medium leading-relaxed text-slate-700">{summary}</p>
          </div>
        ))}
        {!loading && !error && summaries.length === 0 && (
          <p className="rounded-2xl border border-slate-100 bg-white p-4 text-sm font-medium text-slate-500">
            Магазин не вернул краткое объяснение для этого товара.
          </p>
        )}
        {typing && (
          <div className="flex items-center gap-2 px-2 text-xs font-semibold text-slate-400">
            <span className="flex gap-1">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#6595FE]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#6595FE] [animation-delay:120ms]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#6595FE] [animation-delay:240ms]" />
            </span>
            Ассистент готовит ответ…
          </div>
        )}
      </div>

      {!loading && !error && coverage && (
        <div className="mt-4 rounded-[22px] border border-[#D7E2FD] bg-[#F5F7FF] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="flex items-center gap-2 text-sm font-extrabold text-[#284E9C]">
              <CheckCircle2 className="h-4 w-4" />
              Условия и цитаты из правил
            </p>
            <Badge tone="blue">{coverage.terms_version}</Badge>
          </div>
          <p className="mt-1 text-xs font-medium text-slate-500">
            Срок защиты: {coverageDays ? `${coverageDays} дней` : 'указан в полисе'} ·{' '}
            {typeof coverage.premium_percent === 'number'
              ? `Расчётная ставка премии — ${formatPercent(coverage.premium_percent)} от цены товара; точную сумму подтвердит предложение магазина.`
              : 'Премия рассчитывается в предложении магазина.'}
          </p>
          <div className="mt-3 max-h-64 space-y-2 overflow-y-auto pr-1">
            {coverage.clauses.map((clause) => {
              const text = clause.text || clause.clause_text || '';
              const citation = clause.citation || 'Условие полиса';
              return (
                <div key={clause.clause_id} className="rounded-2xl border border-white bg-white/90 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={clause.type === 'exclusion' ? 'red' : 'blue'}>
                      {clause.risk_code ? labelRisk(clause.risk_code) : clause.type || 'Условие'}
                    </Badge>
                    {typeof clause.payout_percent === 'number' && Number.isFinite(clause.payout_percent) && (
                      <Badge tone="blue">Выплата {formatPercent(clause.payout_percent)}</Badge>
                    )}
                    <span className="text-[11px] font-extrabold text-slate-400">{citation}</span>
                  </div>
                  <p className="mt-2 text-xs font-medium leading-relaxed text-slate-700">{text}</p>
                </div>
              );
            })}
          </div>
          {!typing && (
            <div className="mt-4 rounded-2xl border border-[#D7E2FD] bg-white p-3.5">
              <p className="text-xs font-medium leading-relaxed text-slate-600">
                {hasInsurance
                  ? 'Защита выбрана. Магазин рассчитает премию по составу корзины перед выпуском полиса.'
                  : 'Премия будет показана в предложении магазина перед выпуском полиса.'}
              </p>
              <Button className="mt-3 w-full" onClick={onBuy} disabled={buying}>
                {buying ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
                {hasInsurance ? 'Оформить полис' : 'Добавить и оформить полис'}
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
