import { useEffect, useState } from 'react';
import { CalendarClock, CheckCircle2, FileCheck2, Loader2, RefreshCw, ShieldCheck } from 'lucide-react';
import { getApiErrorMessage, getPolicy, getPolicyReceipt, ShopApiError, type PolicyReceiptDto } from '@/api/shopApi';
import { formatIsoDate } from '@/data/dates';
import { Button } from './ui';

const MAX_RECEIPT_ATTEMPTS = 60;

function waitOneSecond(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 1_000));
}

function formatReceiptText(text: string): string {
  return text.replace(/\b\d{4}-\d{2}-\d{2}\b/g, (isoDate) => formatIsoDate(isoDate));
}

export function PolicyReceiptCard({
  policyId,
  initialStatus,
  active,
  onPolicyStatusChange,
}: {
  policyId: string;
  initialStatus: string;
  active: boolean;
  onPolicyStatusChange?: (policyId: string, status: string) => void;
}) {
  const [receipt, setReceipt] = useState<PolicyReceiptDto | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [policyStatus, setPolicyStatus] = useState(initialStatus);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    const isCancelled = () => cancelled;

    async function loadReceipt() {
      setLoading(true);
      setError(null);
      setReceipt(null);
      let status = initialStatus;
      setPolicyStatus(status);
      try {
        for (let attempt = 0; attempt < MAX_RECEIPT_ATTEMPTS; attempt += 1) {
          if (isCancelled()) return;
          if (status === 'issuing') {
            await waitOneSecond();
            if (isCancelled()) return;
            const policy = await getPolicy(policyId);
            if (isCancelled()) return;
            status = policy.status;
            setPolicyStatus(status);
            onPolicyStatusChange?.(policyId, status);
            continue;
          }

          if (status !== 'issued' && status !== 'active') return;
          try {
            const response = await getPolicyReceipt(policyId);
            if (!isCancelled()) setReceipt(response.receipt);
            return;
          } catch (requestError) {
            if (!(requestError instanceof ShopApiError) || requestError.status !== 422) throw requestError;
            // A receipt is not available while issuance is still settling. Re-read the policy and retry.
            await waitOneSecond();
            if (isCancelled()) return;
            const policy = await getPolicy(policyId);
            if (isCancelled()) return;
            status = policy.status;
            setPolicyStatus(status);
            onPolicyStatusChange?.(policyId, status);
          }
        }
        if (!isCancelled()) setError('Полис оформляется дольше обычного. Попробуйте обновить квитанцию через минуту.');
      } catch (requestError) {
        if (!isCancelled()) setError(getApiErrorMessage(requestError));
      } finally {
        if (!isCancelled()) setLoading(false);
      }
    }

    // Loading begins on activation; the panel is only mounted/visible for an expanded policy.
    void loadReceipt();
    return () => {
      cancelled = true;
    };
  }, [active, initialStatus, onPolicyStatusChange, policyId, retryKey]);

  if (!active) return null;

  return (
    <section aria-labelledby={`policy-receipt-${policyId}`} className="rounded-2xl border border-[#D7E2FD] bg-white/90 p-4">
      <div className="flex items-center gap-2">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E9EEFE] text-[#3860BA]">
          <FileCheck2 className="h-4.5 w-4.5" />
        </span>
        <div>
          <h4 id={`policy-receipt-${policyId}`} className="text-sm font-extrabold text-[#112353]">Ваш полис</h4>
          {policyStatus === 'issuing' && <p className="text-xs font-semibold text-slate-500">Полис оформляется…</p>}
        </div>
      </div>

      {loading && <ReceiptSkeleton />}
      {!loading && error && (
        <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3" role="alert">
          <p className="text-xs font-semibold leading-relaxed text-amber-950">{error}</p>
          <Button variant="outline" size="sm" className="mt-2" onClick={() => setRetryKey((value) => value + 1)}>
            <RefreshCw className="h-3.5 w-3.5" /> Повторить
          </Button>
        </div>
      )}
      {!loading && !error && !receipt && policyStatus !== 'issued' && policyStatus !== 'active' && (
        <p className="mt-3 rounded-xl bg-[#F5F7FF] p-3 text-xs font-medium text-slate-600">
          {policyStatus === 'issuing' ? 'Полис оформляется. Квитанция появится после выпуска.' : 'Квитанция появится после выпуска полиса.'}
        </p>
      )}
      {receipt && (
        <div className="mt-3 space-y-4">
          <div>
            <h5 className="text-base font-extrabold leading-relaxed text-[#112353]">{formatReceiptText(receipt.headline)}</h5>
            <p className="mt-1 text-xs font-medium leading-relaxed text-slate-600">{formatReceiptText(receipt.thanks_line)}</p>
          </div>

          <div>
            <p className="mb-2 flex items-center gap-1.5 text-xs font-extrabold text-slate-700">
              <ShieldCheck className="h-4 w-4 text-[#3860BA]" /> Что защищено
            </p>
            {receipt.covered_now.length > 0 ? (
              <ul className="space-y-1.5">
                {receipt.covered_now.map((item, index) => (
                  <li key={`${index}-${item.text}`} className="flex gap-2 text-xs font-medium leading-relaxed text-slate-700">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#3860BA]" /> {formatReceiptText(item.text)}
                  </li>
                ))}
              </ul>
            ) : <p className="text-xs font-medium text-slate-500">Пункты покрытия не указаны.</p>}
          </div>

          <div>
            <p className="mb-2 text-xs font-extrabold text-slate-700">Как подать заявление</p>
            <ol className="space-y-1.5">
              {receipt.how_to_claim.map((step, index) => (
                <li key={`${index}-${step}`} className="flex gap-2 text-xs font-medium leading-relaxed text-slate-600">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#E9EEFE] text-[10px] font-extrabold text-[#3860BA]">{index + 1}</span>
                  {formatReceiptText(step)}
                </li>
              ))}
            </ol>
          </div>

          <div className="flex gap-2 rounded-xl border border-[#D7E2FD] bg-[#F5F7FF] p-3 text-xs font-bold leading-relaxed text-[#284E9C]">
            <CalendarClock className="mt-0.5 h-4 w-4 shrink-0" /> {formatReceiptText(receipt.important_deadline)}
          </div>
        </div>
      )}
    </section>
  );
}

function ReceiptSkeleton() {
  return (
    <div role="status" aria-label="Загружаем квитанцию полиса" className="mt-4 animate-pulse space-y-3">
      <div className="h-5 w-4/5 rounded-lg bg-slate-100" />
      <div className="h-3 w-2/3 rounded-lg bg-slate-100" />
      <div className="h-16 rounded-xl bg-slate-100" />
      <div className="h-12 rounded-xl bg-slate-100" />
      <div className="h-10 rounded-xl bg-[#F5F7FF]" />
      <span className="sr-only"><Loader2 className="h-4 w-4 animate-spin" />Загружаем…</span>
    </div>
  );
}
