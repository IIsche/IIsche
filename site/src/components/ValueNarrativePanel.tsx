import { useEffect, useId, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CircleHelp,
  Droplet,
  Flame,
  Hammer,
  House,
  Loader2,
  PackageX,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Zap,
} from 'lucide-react';
import { formatMoney } from '@/data';
import { getApiErrorMessage, getValueNarrative, ShopApiError, type ValueNarrativeDto } from '@/api/shopApi';
import { useToast } from '@/store';
import { Button, Card } from './ui';

const SCENARIO_ICONS: Record<string, typeof Smartphone> = {
  FALL: Smartphone,
  LIQUID: Droplet,
  WATER: Droplet,
  MECHANICAL: Hammer,
  THEFT_HOME: House,
  FIRE: Flame,
  POWER_SURGE: Zap,
  LOSS: PackageX,
};

function sanitizeNarrativeText(value: string): string {
  const riskCodes = 'FALL|LIQUID|WATER|MECHANICAL|THEFT_HOME|FIRE|POWER_SURGE|LOSS';
  return value
    .replace(/(?:по\s+)?(?:clause_id|coverage_id|exclusion_id|risk_code)\s*(?:[:=]\s*|\s+)[A-Z0-9_-]+\b/gi, ' ')
    .replace(/\b(?:COVERAGE|EXCLUSION|CLAUSE)[_-]\d+\b/gi, ' ')
    .replace(
      new RegExp(`(^|[^A-Za-zА-Яа-яЁё0-9_])(?:риск|risk)(?:_code)?\\s*[:=]?\\s*(?:${riskCodes})\\b`, 'gi'),
      '$1',
    )
    .replace(/\s+([,.;:!?])/g, '$1')
    .replace(/\(\s*\)|\[\s*\]|\{\s*\}/g, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

interface LoadState {
  key: string;
  narrative: ValueNarrativeDto | null;
  error: string | null;
  unavailable: boolean;
  loading: boolean;
}

export function ValueNarrativePanel({
  cartId,
  itemCount,
  itemsKey,
  onGoCatalog,
  offerNarrative,
  narrativeRequest,
}: {
  cartId: string | null;
  itemCount: number;
  itemsKey: string;
  onGoCatalog: () => void;
  offerNarrative: ValueNarrativeDto | null;
  narrativeRequest?: Promise<ValueNarrativeDto | null>;
}) {
  const [state, setState] = useState<LoadState>({ key: '', narrative: null, error: null, unavailable: false, loading: false });
  const [showAllConditions, setShowAllConditions] = useState(false);
  const { push } = useToast();
  const requestId = useRef(0);
  const headingId = useId();
  const activeKey = `${cartId || ''}:${itemsKey}`;

  function loadForKey(cart: string, key: string, id: number) {
    getValueNarrative(cart)
      .then((result) => {
        if (requestId.current === id) {
          setState({ key, narrative: result.narrative, error: null, unavailable: false, loading: false });
        }
      })
      .catch((error: unknown) => {
        if (requestId.current !== id) return;
        if (error instanceof ShopApiError && error.code === 'CART_NOT_FOUND') {
          const message = getApiErrorMessage(error);
          setState({ key, narrative: null, error: message, unavailable: false, loading: false });
          push('Корзина устарела', message);
          onGoCatalog();
          return;
        }
        if (error instanceof ShopApiError && error.code === 'CART_IS_EMPTY') {
          setState({ key, narrative: null, error: null, unavailable: false, loading: false });
          push('Корзина пуста', 'Добавьте товар, чтобы посмотреть условия защиты.');
          return;
        }
        const unavailable = error instanceof ShopApiError && (error.status === 502 || error.code === 'AGENT_UNAVAILABLE');
        const message = getApiErrorMessage(error);
        setState({
          key,
          narrative: null,
          error: unavailable ? null : message,
          unavailable,
          loading: false,
        });
        if (!unavailable) push('Не удалось загрузить объяснение', message);
      });
  }

  function retryNarrative() {
    if (!cartId || itemCount === 0) return;
    const id = requestId.current + 1;
    requestId.current = id;
    setState({ key: activeKey, narrative: null, error: null, unavailable: false, loading: true });
    loadForKey(cartId, activeKey, id);
  }

  useEffect(() => {
    if (!cartId || itemCount === 0) return;
    const id = requestId.current + 1;
    requestId.current = id;

    if (!offerNarrative && narrativeRequest) {
      narrativeRequest
        .then((narrative) => {
          if (requestId.current === id) {
            setState({
              key: activeKey,
              narrative,
              error: null,
              unavailable: !narrative,
              loading: false,
            });
          }
        })
        .catch(() => {
          if (requestId.current === id) {
            setState({ key: activeKey, narrative: null, error: null, unavailable: true, loading: false });
          }
        });
    } else if (!offerNarrative) {
      loadForKey(cartId, activeKey, id);
    }

    return () => {
      requestId.current += 1;
    };
    // `itemsKey` represents the server cart composition; insurance selection alone does not change it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cartId, itemCount, itemsKey, narrativeRequest, offerNarrative]);

  if (!cartId || itemCount === 0) return null;
  const stateIsCurrent = state.key === activeKey;
  const currentState = stateIsCurrent ? state : { key: activeKey, narrative: null, error: null, unavailable: false, loading: true };
  const narrative = offerNarrative || currentState.narrative;
  const headline = narrative ? sanitizeNarrativeText(narrative.headline) : '';
  const whyItMatters = narrative?.why_it_matters
    .map((point) => ({ ...point, text: sanitizeNarrativeText(point.text) }))
    .filter((point) => point.text.length > 0) ?? [];
  const scenarios = narrative?.scenarios
    .map((scenario) => ({
      ...scenario,
      title: sanitizeNarrativeText(scenario.title),
      text: sanitizeNarrativeText(scenario.text),
    }))
    .filter((scenario) => scenario.title.length > 0 || scenario.text.length > 0) ?? [];
  const honestExclusions = narrative?.honest_exclusions
    .map((exclusion) => ({ ...exclusion, text: sanitizeNarrativeText(exclusion.text) }))
    .filter((exclusion) => exclusion.text.length > 0) ?? [];
  if (stateIsCurrent && !currentState.loading && !narrative && !currentState.error && !currentState.unavailable) return null;

  return (
    <section aria-labelledby={headingId} className="mb-5">
      <Card className="overflow-hidden border-[#D7E2FD] bg-white">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E9EEFE] bg-gradient-to-r from-[#F5F7FF] via-white to-[#FFF8F0] px-5 py-4 sm:px-6">
          <div>
            <p className="text-[11px] font-extrabold uppercase tracking-[0.15em] text-[#3860BA]">Понятная защита</p>
            <h2 id={headingId} className="mt-1 text-lg font-extrabold text-[#112353] sm:text-xl">Что вы получаете</h2>
          </div>
          {narrative && (
            <div className="rounded-2xl bg-white/90 px-3.5 py-2 text-right shadow-sm">
              <p className="text-[11px] font-bold text-slate-500">Премия за период защиты</p>
              <p className="text-sm font-extrabold text-[#3860BA]">{formatMoney(narrative.premium_rub)}</p>
            </div>
          )}
        </div>

        <div className="p-5 sm:p-6">
          {currentState.loading && !offerNarrative && <ValueNarrativeSkeleton />}
          {!currentState.loading && currentState.unavailable && (
            <div className="rounded-2xl border border-[#D7E2FD] bg-[#F5F7FF] p-4 text-sm font-medium leading-relaxed text-slate-600">
              Подробный разбор временно недоступен. Условия и статус защиты можно проверить в разделе «Мои полисы».
            </div>
          )}
          {!currentState.loading && currentState.error && !offerNarrative && (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4" role="alert">
              <p className="text-sm font-semibold text-amber-900">{currentState.error}</p>
              <Button variant="outline" size="sm" className="mt-3" onClick={retryNarrative}>
                <RefreshCw className="h-3.5 w-3.5" /> Повторить запрос
              </Button>
            </div>
          )}
          {narrative && (
            <div className="space-y-5">
              {headline && <p className="max-w-4xl text-base font-extrabold leading-relaxed text-[#112353] sm:text-lg">{headline}</p>}
              {whyItMatters.length > 0 && (
                <ul className="grid gap-2 sm:grid-cols-2">
                  {whyItMatters.slice(0, showAllConditions ? whyItMatters.length : 3).map((point, index) => (
                    <li key={`${index}-${point.text}`} className="flex gap-2.5 rounded-2xl bg-[#F7F9FF] p-3 text-sm font-medium leading-relaxed text-slate-700">
                      <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#E9EEFE] text-[#3860BA]">
                        <Check className="h-3.5 w-3.5" />
                      </span>
                      {point.text}
                    </li>
                  ))}
                </ul>
              )}

              <div>
                <h3 className="mb-2.5 text-sm font-extrabold text-slate-800">Примеры защиты</h3>
                <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
                  {scenarios.slice(0, showAllConditions ? scenarios.length : 3).map((scenario, index) => {
                    const Icon = SCENARIO_ICONS[scenario.risk_code] || ShieldCheck;
                    return (
                      <article key={`${scenario.risk_code}-${index}`} className="rounded-2xl border border-[#D7E2FD] bg-[#F8FAFF] p-3.5">
                        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-white text-[#3860BA] shadow-sm"><Icon className="h-4.5 w-4.5" /></span>
                        <h4 className="mt-2.5 text-sm font-extrabold text-[#112353]">{scenario.title}</h4>
                        <p className="mt-1 text-lg font-extrabold text-[#3860BA]">до {formatMoney(scenario.max_payout_rub)}</p>
                        {scenario.text && <p className="mt-1 text-xs font-medium leading-relaxed text-slate-500">{scenario.text}</p>}
                      </article>
                    );
                  })}
                </div>
                {scenarios.length === 0 && (
                  <p className="rounded-2xl bg-[#F8FAFF] p-3 text-sm font-medium text-slate-500">Подробности по сценариям пока не указаны.</p>
                )}
              </div>

              <details
                open={showAllConditions}
                onToggle={(event) => {
                  const isOpen = event.currentTarget.open;
                  if (isOpen !== showAllConditions) setShowAllConditions(isOpen);
                }}
                className="rounded-2xl border border-amber-200 bg-amber-50/90 p-4"
              >
                <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-extrabold text-amber-950">
                  <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
                  Честные исключения ({honestExclusions.length})
                </summary>
                {honestExclusions.length > 0 ? (
                  <ul className="mt-2 space-y-2">
                    {honestExclusions.slice(0, showAllConditions ? honestExclusions.length : 2).map((exclusion, index) => (
                      <li key={`${index}-${exclusion.text}`} className="flex gap-2 text-xs font-medium leading-relaxed text-amber-950">
                        <CircleHelp className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" /> {exclusion.text}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-xs font-medium text-amber-950">Список исключений не возвращён.</p>
                )}
              </details>

              <p className="text-xs font-semibold text-slate-500">
                Страховая сумма — до {formatMoney(narrative.coverage_amount_rub)}. Суммы и сценарии — по условиям Shop API.
              </p>
              <Button
                variant="outline"
                size="sm"
                aria-expanded={showAllConditions}
                onClick={() => setShowAllConditions((expanded) => !expanded)}
              >
                {showAllConditions ? 'Скрыть подробности' : 'Показать все условия'}
              </Button>
            </div>
          )}
        </div>
      </Card>
    </section>
  );
}

function ValueNarrativeSkeleton() {
  return (
    <div aria-label="Загружаем объяснение защиты" role="status" className="animate-pulse space-y-4">
      <div className="h-5 max-w-2xl rounded-lg bg-slate-100" />
      <div className="grid gap-2 sm:grid-cols-2">
        <div className="h-12 rounded-2xl bg-slate-100" />
        <div className="h-12 rounded-2xl bg-slate-100" />
      </div>
      <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
        {[0, 1, 2].map((item) => <div key={item} className="h-28 rounded-2xl bg-slate-100" />)}
      </div>
      <div className="h-20 rounded-2xl bg-amber-50" />
      <span className="sr-only"><Loader2 className="h-4 w-4 animate-spin" />Загружаем…</span>
    </div>
  );
}
