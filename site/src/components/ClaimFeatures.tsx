import { useEffect, useState, type FormEvent } from 'react';
import {
  AlertCircle,
  ArrowDown,
  CheckCircle2,
  CircleHelp,
  Loader2,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type { Claim, Policy } from '@/types';
import { formatMoney } from '@/data';
import {
  appealClaim,
  createClaimAssist,
  createDemoClaim,
  getApiErrorMessage,
  getClaim,
  getExplainDenial,
  labelRisk,
  type AppealRequestDto,
  type AppealResponseDto,
  type ClaimAssistDto,
  type ClaimDetailsDto,
  type ClaimAssistBreakdownDto,
  type DemoClaimResponseDto,
  type ExplainDenialDto,
} from '@/api/shopApi';
import { replaceSavedClaim, saveDemoClaim, toUiClaim } from '@/api/orderHistory';
import { dateInputInYekaterinburg, todayInYekaterinburg, toYekaterinburgIsoDate } from '@/data/dates';
import { useToast } from '@/store';
import { Badge, Button, Card, Dialog } from './ui';

const RISK_CODES = [
  'FALL',
  'LIQUID',
  'MECHANICAL',
  'THEFT_HOME',
  'THEFT_STREET',
  'LOSS',
  'WEAR',
  'FIRE',
  'POWER_SURGE',
  'SOFTWARE',
  'NEGLIGENCE',
  'INTENT',
];

const RISK_CHIP_LABELS: Record<string, string> = {
  THEFT_HOME: 'Дом / офис',
  THEFT_STREET: 'Улица / транспорт',
};

const BREAKDOWN_LABELS: Record<string, string> = {
  loss_base: 'Размер ущерба',
  proportional: 'Пропорциональная выплата',
  franchise: 'Франшиза',
  limit: 'С учётом лимита',
  coverage: 'Покрытие',
};

// TODO: use the API's shared verdict enum instead of treating unknown values as denials.
function normalizeVerdict(verdict: string): 'Выплата' | 'Отказ' {
  return ['payout', 'paid', 'approved', 'accepted', 'выплата', 'оплата'].includes(verdict.toLowerCase())
    ? 'Выплата'
    : 'Отказ';
}

function displayBreakdownValue(value: string): string {
  if (!/^-?\d+(?:\.\d+)?$/.test(value)) return value;
  const amount = Number(value);
  return Number.isFinite(amount) ? formatMoney(Math.round(amount)) : value;
}

// TODO: consume structured risk-code suggestions from the API instead of parsing explanation text.
function suggestedRiskCode(explanation: ExplainDenialDto, currentCode: string): string {
  for (const item of explanation.what_could_change) {
    const match = /\b([A-Z][A-Z_]{2,})\b/.exec(item);
    if (match && RISK_CODES.includes(match[1])) return match[1];
  }
  return currentCode || RISK_CODES[0];
}

export function ClaimAssistSection({
  policy,
  orderId,
  onClaimCreated,
}: {
  policy: Policy;
  orderId: string;
  onClaimCreated: (claim: Claim, eventName: string, response: DemoClaimResponseDto) => void;
}) {
  const { push } = useToast();
  const [description, setDescription] = useState('');
  const [occurredAt, setOccurredAt] = useState(todayInYekaterinburg());
  const [damageAmount, setDamageAmount] = useState('');
  const [submittedDescription, setSubmittedDescription] = useState('');
  const [assist, setAssist] = useState<ClaimAssistDto | null>(null);
  const [loading, setLoading] = useState(false);
  const [filing, setFiling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [claimSaved, setClaimSaved] = useState(false);

  async function runAssist(userDescription: string, riskCodeHint: string | null) {
    const cleanDescription = userDescription.trim();
    const cleanDamageAmount = damageAmount.trim().replace(',', '.');
    if (!cleanDescription) {
      setError('Опишите, что произошло.');
      return;
    }
    if (cleanDamageAmount && !/^\d+(?:\.\d{1,2})?$/.test(cleanDamageAmount)) {
      setError('Сумма ущерба должна быть числом в рублях.');
      return;
    }
    setSubmittedDescription(cleanDescription);
    setAssist(null);
    setError(null);
    setClaimSaved(false);
    setLoading(true);
    try {
      const result = await createClaimAssist({
        policy_id: policy.id,
        user_description: cleanDescription,
        occurred_at: toYekaterinburgIsoDate(occurredAt) ?? null,
        damage_amount: cleanDamageAmount || null,
        risk_code_hint: riskCodeHint,
      });
      setAssist(result.assist);
    } catch (requestError) {
      const message = getApiErrorMessage(requestError);
      setError(message);
      push('Не удалось проверить случай', message);
    } finally {
      setLoading(false);
    }
  }

  async function fileClaim() {
    if (!assist?.risk_code || !assist.verdict || !submittedDescription) return;
    setFiling(true);
    setError(null);
    const amount = damageAmount.trim().replace(',', '.') || String(Math.round(policy.productPrice));
    const occurredAtIso = toYekaterinburgIsoDate(occurredAt);
    const eventName = assist.risk_name || labelRisk(assist.risk_code);
    try {
      const response = await createDemoClaim({
        order_id: orderId,
        risk_code: assist.risk_code,
        damage_amount: amount,
        description: submittedDescription,
      });
      const mappedClaim = toUiClaim(policy.id, eventName, response);
      const claim: Claim = {
        ...mappedClaim,
        damageAmount: amount,
        ...(occurredAtIso ? { occurredAt: occurredAtIso } : {}),
      };
      saveDemoClaim(policy.id, eventName, response, claim);
      onClaimCreated(claim, eventName, response);
      setClaimSaved(true);
      push('Заявление зарегистрировано', eventName);
    } catch (requestError) {
      const message = getApiErrorMessage(requestError);
      setError(message);
      push('Не удалось зарегистрировать заявление', message);
    } finally {
      setFiling(false);
    }
  }

  const isAmbiguous = Boolean(assist?.clarifying_question) && (!assist?.risk_code || !assist?.verdict);
  const isResolved = Boolean(assist?.risk_code && assist.verdict);

  return (
    <Card className="p-4 sm:p-5">
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-[#E9EEFE] text-[#3860BA]">
          <CircleHelp className="h-5 w-5" />
        </span>
        <div>
          <h4 className="text-sm font-extrabold text-[#112353]">Подать заявление</h4>
          <p className="mt-1 text-xs font-medium leading-relaxed text-slate-500">
            Опишите ситуацию — Shop API подскажет подходящий случай и предварительную сумму.
          </p>
        </div>
      </div>

      <form
        className="mt-4 space-y-3"
        onSubmit={(event: FormEvent<HTMLFormElement>) => {
          event.preventDefault();
          void runAssist(description, null);
        }}
      >
        <div>
          <label htmlFor={`claim-description-${policy.id}`} className="mb-1.5 block text-xs font-extrabold text-slate-600">
            Что произошло?
          </label>
          <textarea
            id={`claim-description-${policy.id}`}
            value={description}
            maxLength={2_000}
            required
            rows={3}
            disabled={loading || filing}
            onChange={(event) => {
              setDescription(event.currentTarget.value);
              setAssist(null);
              setSubmittedDescription('');
              setClaimSaved(false);
              setError(null);
            }}
            placeholder="Например: телефон выскользнул из рук и треснул экран"
            className="w-full resize-y rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-medium leading-relaxed text-slate-800 outline-none transition-shadow placeholder:text-slate-400 focus:border-[#6595FE] focus:ring-4 focus:ring-[#6595FE]/15 disabled:bg-slate-50"
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor={`claim-date-${policy.id}`} className="mb-1.5 block text-xs font-extrabold text-slate-600">Дата события</label>
            <input
              id={`claim-date-${policy.id}`}
              type="date"
              value={occurredAt}
              disabled={loading || filing}
              onChange={(event) => setOccurredAt(event.currentTarget.value)}
              className="h-11 w-full rounded-2xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-800 outline-none focus:border-[#6595FE] focus:ring-2 focus:ring-[#6595FE]/20 disabled:bg-slate-50"
            />
          </div>
          <div>
            <label htmlFor={`claim-amount-${policy.id}`} className="mb-1.5 block text-xs font-extrabold text-slate-600">Сумма ущерба, ₽ · необязательно</label>
            <input
              id={`claim-amount-${policy.id}`}
              type="text"
              inputMode="decimal"
              value={damageAmount}
              disabled={loading || filing}
              onChange={(event) => setDamageAmount(event.currentTarget.value)}
              placeholder={`По умолчанию ${formatMoney(policy.productPrice)}`}
              className="h-11 w-full rounded-2xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-800 outline-none focus:border-[#6595FE] focus:ring-2 focus:ring-[#6595FE]/20 disabled:bg-slate-50"
            />
          </div>
        </div>
        <Button type="submit" disabled={loading || filing || policy.status !== 'active'}>
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldAlert className="h-4 w-4" />}
          {loading ? 'Проверяем…' : 'Проверить случай'}
        </Button>
        {policy.status !== 'active' && (
          <p className="text-xs font-semibold text-slate-500">Форма станет доступна после выпуска полиса.</p>
        )}
      </form>

      {error && (
        <div role="alert" className="mt-3 rounded-2xl border border-amber-200 bg-amber-50 p-3 text-xs font-semibold leading-relaxed text-amber-950">
          {error}
        </div>
      )}

      {isAmbiguous && assist && (
        <div className="mt-4 rounded-2xl border border-[#D7E2FD] bg-[#F5F7FF] p-4">
          <p className="text-[11px] font-extrabold uppercase tracking-wide text-[#3860BA]">Вы описали</p>
          <p className="mt-1 text-sm font-semibold text-slate-800">«{submittedDescription}»</p>
          <h5 className="mt-3 text-sm font-extrabold text-[#112353]">{assist.clarifying_question || assist.message}</h5>
          <div className="mt-3 flex flex-wrap gap-2">
            {(assist.candidate_risk_codes || []).map((riskCode) => (
              <Button
                key={riskCode}
                type="button"
                variant="outline"
                size="sm"
                disabled={loading}
                onClick={() => void runAssist(submittedDescription, riskCode)}
              >
                {RISK_CHIP_LABELS[riskCode] || labelRisk(riskCode)}
              </Button>
            ))}
          </div>
        </div>
      )}

      {assist && !isAmbiguous && (
        <div className={`mt-4 rounded-2xl border p-4 ${assist.verdict === 'denial' ? 'border-red-200 bg-red-50/80' : 'border-[#D7E2FD] bg-[#F5F7FF]'}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-extrabold uppercase tracking-wide text-slate-500">Предварительная оценка</p>
            {assist.verdict === 'payout' && <Badge tone="success"><CheckCircle2 className="h-3.5 w-3.5" /> Покрывается</Badge>}
            {assist.verdict === 'denial' && <Badge tone="red"><XCircle className="h-3.5 w-3.5" /> Не покрывается</Badge>}
          </div>
          <p className="mt-2 text-sm font-extrabold leading-relaxed text-[#112353]">{assist.message}</p>
          {assist.amount_rub !== null && assist.amount_rub !== undefined && (
            <p className={`mt-2 text-2xl font-extrabold ${assist.verdict === 'denial' ? 'text-red-700' : 'text-[#3860BA]'}`}>
              {formatMoney(assist.amount_rub)}
            </p>
          )}
          {(assist.citation || assist.clause_text) && (
            <blockquote className="mt-3 rounded-xl border border-white/80 bg-white/85 p-3 text-xs font-medium leading-relaxed text-slate-700">
              {assist.citation && <span className="font-extrabold text-[#3860BA]">{assist.citation}: </span>}
              {assist.clause_text}
            </blockquote>
          )}
          {assist.breakdown && assist.breakdown.length > 0 && <BreakdownTable breakdown={assist.breakdown} />}
          {assist.risk_code && assist.verdict && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/70 pt-3">
              <p className="text-xs font-semibold text-slate-500">Это предварительная оценка, не окончательное решение.</p>
              <Button type="button" size="sm" onClick={() => void fileClaim()} disabled={filing || claimSaved}>
                {filing ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
                {filing ? 'Отправляем…' : claimSaved ? 'Заявление отправлено' : 'Подать заявление'}
              </Button>
            </div>
          )}
        </div>
      )}
      {assist && !isAmbiguous && !isResolved && (
        <p className="mt-3 rounded-xl bg-[#F5F7FF] p-3 text-xs font-medium text-slate-600">{assist.message}</p>
      )}
    </Card>
  );
}

function BreakdownTable({ breakdown }: { breakdown: ClaimAssistBreakdownDto[] }) {
  return (
    <details className="mt-3 rounded-xl border border-white/80 bg-white/80 p-3">
      <summary className="cursor-pointer text-xs font-extrabold text-slate-700">Как получилась сумма</summary>
      <div className="mt-2 divide-y divide-slate-100">
        {breakdown.map((row, index) => (
          <div key={`${row.step}-${index}`} className="grid gap-1 py-2 text-xs sm:grid-cols-[1fr_auto] sm:gap-3">
            <div>
              <p className="font-bold text-slate-700">{BREAKDOWN_LABELS[row.step] || row.step.replaceAll('_', ' ')}</p>
              {row.formula && <code className="mt-0.5 block break-all text-[10px] text-slate-400">{row.formula}</code>}
            </div>
            <p className="font-extrabold text-slate-900 sm:text-right">{displayBreakdownValue(row.value)}</p>
          </div>
        ))}
      </div>
    </details>
  );
}

export function ClaimFeaturePanel({
  claim: initialClaim,
  productPrice,
  onUpdated,
}: {
  claim: Claim;
  productPrice: number;
  onUpdated: (claim: Claim) => void;
}) {
  const [claim, setClaim] = useState(initialClaim);
  const [explanation, setExplanation] = useState<ExplainDenialDto | null>(null);
  const [explainLoading, setExplainLoading] = useState(true);
  const [explainError, setExplainError] = useState<string | null>(null);
  const [explainVersion, setExplainVersion] = useState(0);
  const [appealOpen, setAppealOpen] = useState(false);
  const [appealResult, setAppealResult] = useState<AppealResponseDto | null>(null);
  const { push } = useToast();

  useEffect(() => {
    if (claim.verdict !== 'Отказ') return;
    let cancelled = false;
    getExplainDenial(claim.id)
      .then((result) => {
        if (!cancelled) setExplanation(result.explanation);
      })
      .catch((requestError: unknown) => {
        if (!cancelled) setExplainError(getApiErrorMessage(requestError));
      })
      .finally(() => {
        if (!cancelled) setExplainLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [claim.id, claim.verdict, explainVersion]);

  async function handleAppeal(body: AppealRequestDto): Promise<AppealResponseDto> {
    try {
      const result = await appealClaim(claim.id, body);
      let latestClaim: ClaimDetailsDto | null = null;
      try {
        latestClaim = await getClaim(claim.id);
      } catch {
        // The appeal response still contains the updated verdict and amount if the follow-up read fails.
      }
      const updated = mapAppealedClaim(claim, result, latestClaim, body);
      setClaim(updated);
      replaceSavedClaim(claim.policyId, claim.id, updated);
      onUpdated(updated);
      setAppealResult(result);
      setExplanation(null);
      setExplainError(null);
      setExplainLoading(updated.verdict === 'Отказ');
      setExplainVersion((version) => version + 1);
      push(
        normalizeVerdict(result.old_verdict) === normalizeVerdict(result.new_verdict)
          ? 'Решение не изменилось'
          : 'Решение пересмотрено',
        `${normalizeVerdict(result.new_verdict)} · ${formatMoney(result.new_amount_rub)}`,
      );
      return result;
    } catch (requestError) {
      const message = getApiErrorMessage(requestError);
      push('Не удалось пересчитать заявление', message);
      throw requestError;
    }
  }

  const canAppeal = explanation?.possible_appeal === true;
  const appealRiskCode = explanation ? suggestedRiskCode(explanation, claim.eventCode) : claim.eventCode;

  return (
    <div className="mt-3 space-y-3">
      {claim.verdict === 'Отказ' && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4" aria-labelledby={`denial-explanation-${claim.id}`}>
          <div className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-red-50 text-red-600"><AlertCircle className="h-4 w-4" /></span>
            <h4 id={`denial-explanation-${claim.id}`} className="text-sm font-extrabold text-slate-900">Почему отказ</h4>
          </div>
          {explainLoading && <ExplainSkeleton />}
          {!explainLoading && explainError && (
            <div role="alert" className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3">
              <p className="text-xs font-semibold leading-relaxed text-amber-950">{explainError}</p>
              <Button variant="outline" size="sm" className="mt-2" onClick={() => {
                setExplanation(null);
                setExplainError(null);
                setExplainLoading(true);
                setExplainVersion((version) => version + 1);
              }}>
                <RefreshCw className="h-3.5 w-3.5" /> Повторить
              </Button>
            </div>
          )}
          {!explainLoading && explanation && (
            <>
              <ul className="mt-3 space-y-2">
                {explanation.summary.map((item, index) => (
                  <li key={`${index}-${item.text}`} className="rounded-xl bg-[#F8F9FE] p-3 text-xs font-medium leading-relaxed text-slate-700">{item.text}</li>
                ))}
              </ul>
              {explanation.what_could_change.length > 0 && (
                <div className="mt-3 rounded-xl border border-[#D7E2FD] bg-[#F5F7FF] p-3">
                  <p className="text-xs font-extrabold text-[#284E9C]">Что могло бы изменить ситуацию</p>
                  <ul className="mt-2 space-y-1.5">
                    {explanation.what_could_change.map((item, index) => (
                      <li key={`${index}-${item}`} className="flex gap-2 text-xs font-medium leading-relaxed text-slate-700">
                        <ArrowDown className="mt-0.5 h-3.5 w-3.5 shrink-0 rotate-[-45deg] text-[#3860BA]" /> {item}
                      </li>
                    ))}
                  </ul>
                  {canAppeal && (
                    <Button size="sm" className="mt-3" onClick={() => {
                      setAppealResult(null);
                      setAppealOpen(true);
                    }}>
                      <RefreshCw className="h-4 w-4" /> Оспорить
                    </Button>
                  )}
                </div>
              )}
            </>
          )}
          {!explainLoading && explanation && explanation.what_could_change.length === 0 && canAppeal && (
            <Button size="sm" className="mt-3" onClick={() => {
              setAppealResult(null);
              setAppealOpen(true);
            }}>
              <RefreshCw className="h-4 w-4" /> Оспорить
            </Button>
          )}
        </section>
      )}

      {appealResult && <AppealOutcome result={appealResult} />}
      {appealOpen && explanation && (
        <AppealFormDialog
          claim={claim}
          productPrice={productPrice}
          suggestedRiskCode={appealRiskCode}
          onClose={() => setAppealOpen(false)}
          onSubmit={handleAppeal}
        />
      )}
    </div>
  );
}

function mapAppealedClaim(
  current: Claim,
  appeal: AppealResponseDto,
  latest: ClaimDetailsDto | null,
  body: AppealRequestDto,
): Claim {
  const rawVerdict = latest?.new_verdict || latest?.verdict || appeal.new_verdict;
  const amountValue = latest?.new_amount_rub ?? latest?.amount_rub ?? appeal.new_amount_rub;
  const amount = Number(amountValue);
  const riskCode = latest?.risk_code || body.risk_code;
  const citation = latest?.citation || appeal.citation;
  const clauseText = latest?.clause_text || '';
  return {
    ...current,
    eventCode: riskCode,
    eventName: labelRisk(riskCode),
    verdict: normalizeVerdict(rawVerdict),
    payoutAmount: Number.isFinite(amount) ? amount : appeal.new_amount_rub,
    quote: [citation, clauseText && !clauseText.includes(citation) ? clauseText : ''].filter(Boolean).join(': ')
      || current.quote,
    clauseId: latest?.clause_id || appeal.clause_id,
    ...(body.occurred_at ? { occurredAt: body.occurred_at } : {}),
    damageAmount: body.damage_amount,
    ...(latest?.created_at ? { createdAt: latest.created_at } : {}),
  };
}

function ExplainSkeleton() {
  return (
    <div role="status" aria-label="Загружаем объяснение отказа" className="mt-3 animate-pulse space-y-2">
      {[0, 1, 2].map((item) => <div key={item} className="h-10 rounded-xl bg-slate-100" />)}
      <div className="h-20 rounded-xl bg-[#F5F7FF]" />
      <span className="sr-only"><Loader2 className="h-4 w-4 animate-spin" />Загружаем…</span>
    </div>
  );
}

function AppealFormDialog({
  claim,
  productPrice,
  suggestedRiskCode,
  onClose,
  onSubmit,
}: {
  claim: Claim;
  productPrice: number;
  suggestedRiskCode: string;
  onClose: () => void;
  onSubmit: (body: AppealRequestDto) => Promise<AppealResponseDto>;
}) {
  const [riskCode, setRiskCode] = useState(suggestedRiskCode);
  const [occurredAt, setOccurredAt] = useState(dateInputInYekaterinburg(claim.occurredAt || claim.createdAt));
  const [damageAmount, setDamageAmount] = useState(claim.damageAmount || String(Math.round(productPrice)));
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AppealResponseDto | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!/^\d+(?:[.,]\d{1,2})?$/.test(damageAmount.trim())) {
      setError('Введите сумму ущерба числом.');
      return;
    }
    const occurredAtIso = toYekaterinburgIsoDate(occurredAt);
    if (!occurredAtIso) {
      setError('Укажите корректную дату события.');
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const body: AppealRequestDto = {
        risk_code: riskCode,
        damage_amount: damageAmount.trim().replace(',', '.'),
        occurred_at: occurredAtIso,
        ...(description.trim() ? { description: description.trim() } : {}),
      };
      setResult(await onSubmit(body));
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open onClose={onClose} title="Оспорить решение">
      {!result ? (
        <form className="space-y-4" onSubmit={(event) => void handleSubmit(event)}>
          <p className="text-xs font-medium leading-relaxed text-slate-500">
            Уточните тип события или данные ущерба. Магазин пересчитает решение по условиям полиса.
          </p>
          <div>
            <label htmlFor={`appeal-risk-${claim.id}`} className="mb-1.5 block text-xs font-extrabold text-slate-600">Тип события</label>
            <select
              id={`appeal-risk-${claim.id}`}
              value={riskCode}
              onChange={(event) => setRiskCode(event.currentTarget.value)}
              disabled={submitting}
              className="h-11 w-full rounded-2xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-800 outline-none focus:border-[#6595FE] focus:ring-2 focus:ring-[#6595FE]/20"
            >
              {RISK_CODES.map((code) => <option key={code} value={code}>{labelRisk(code)} ({code})</option>)}
            </select>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor={`appeal-date-${claim.id}`} className="mb-1.5 block text-xs font-extrabold text-slate-600">Дата события</label>
              <input
                id={`appeal-date-${claim.id}`}
                type="date"
                value={occurredAt}
                disabled={submitting}
                onChange={(event) => setOccurredAt(event.currentTarget.value)}
                className="h-11 w-full rounded-2xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-800 outline-none focus:border-[#6595FE] focus:ring-2 focus:ring-[#6595FE]/20"
              />
            </div>
            <div>
              <label htmlFor={`appeal-amount-${claim.id}`} className="mb-1.5 block text-xs font-extrabold text-slate-600">Сумма ущерба, ₽</label>
              <input
                id={`appeal-amount-${claim.id}`}
                type="text"
                inputMode="decimal"
                value={damageAmount}
                disabled={submitting}
                onChange={(event) => setDamageAmount(event.currentTarget.value)}
                className="h-11 w-full rounded-2xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-800 outline-none focus:border-[#6595FE] focus:ring-2 focus:ring-[#6595FE]/20"
              />
            </div>
          </div>
          <div>
            <label htmlFor={`appeal-description-${claim.id}`} className="mb-1.5 block text-xs font-extrabold text-slate-600">Комментарий · необязательно</label>
            <textarea
              id={`appeal-description-${claim.id}`}
              rows={3}
              maxLength={2_000}
              value={description}
              disabled={submitting}
              onChange={(event) => setDescription(event.currentTarget.value)}
              placeholder="Например: событие произошло дома, а не на улице"
              className="w-full resize-y rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-medium leading-relaxed text-slate-800 outline-none focus:border-[#6595FE] focus:ring-4 focus:ring-[#6595FE]/15 disabled:bg-slate-50"
            />
          </div>
          {error && <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs font-semibold text-amber-950">{error}</p>}
          <Button type="submit" disabled={submitting} className="w-full">
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
            {submitting ? 'Пересчитываем…' : 'Пересчитать решение'}
          </Button>
        </form>
      ) : (
        <AppealOutcome result={result} />
      )}
    </Dialog>
  );
}

function AppealOutcome({ result }: { result: AppealResponseDto }) {
  const unchanged = normalizeVerdict(result.old_verdict) === normalizeVerdict(result.new_verdict);
  return (
    <div className={`rounded-2xl border p-4 ${unchanged ? 'border-slate-200 bg-slate-50' : 'border-[#B9CCFB] bg-[#F2F6FF]'}`}>
      <div className="flex items-start gap-2">
        {unchanged
          ? <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-slate-500" />
          : <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#3860BA]" />}
        <div>
          <h4 className="text-sm font-extrabold text-[#112353]">
            {unchanged ? 'По новым данным решение не изменилось' : 'Решение пересмотрено'}
          </h4>
          {unchanged && <p className="mt-1 text-xs font-medium text-slate-600">Результат пересчёта — {normalizeVerdict(result.new_verdict).toLowerCase()}.</p>}
        </div>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_auto_1fr] sm:items-center">
        <div className="rounded-xl bg-white/80 p-3">
          <p className="text-[10px] font-extrabold uppercase tracking-wide text-slate-400">Было</p>
          <p className="mt-1 text-sm font-extrabold text-slate-800">{normalizeVerdict(result.old_verdict)}</p>
          <p className="text-base font-extrabold text-slate-800">{formatMoney(result.old_amount_rub)}</p>
        </div>
        <ArrowDown className="mx-auto h-5 w-5 rotate-[-90deg] text-slate-400 sm:rotate-0" />
        <div className="rounded-xl bg-white/80 p-3">
          <p className="text-[10px] font-extrabold uppercase tracking-wide text-slate-400">Стало</p>
          <p className="mt-1 text-sm font-extrabold text-slate-800">{normalizeVerdict(result.new_verdict)}</p>
          <p className="text-base font-extrabold text-[#3860BA]">{formatMoney(result.new_amount_rub)}</p>
        </div>
      </div>
      {result.citation && <p className="mt-3 text-xs font-semibold text-slate-600">Основание: {result.citation}</p>}
    </div>
  );
}
