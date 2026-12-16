import type { Claim, Policy } from '@/types';
import { getPolicy, type DemoClaimResponseDto, type OrderDto, type PolicyDto } from './shopApi';

// TODO: Replace this browser-only demo history with a customer-scoped Shop API list endpoint
// once the backend defines the route and customer ownership/auth contract; do not guess the route here.
export const ORDER_HISTORY_KEY = 'lispolis-order-history';

export interface StoredCheckout {
  orderId: string;
  policyId: string;
  order: OrderDto;
  policy: PolicyDto;
  claims: Array<{ eventName: string; response: DemoClaimResponseDto; uiClaim?: Claim }>;
  savedAt: string;
}

function writeOrderHistory(history: StoredCheckout[]): void {
  try {
    localStorage.setItem(ORDER_HISTORY_KEY, JSON.stringify(history.slice(0, 30)));
  } catch {
    // Browser storage may be disabled or full; the server remains the source of truth.
  }
}

export function readOrderHistory(): StoredCheckout[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(ORDER_HISTORY_KEY) || '[]');
    if (!Array.isArray(value)) return [];
    return value.flatMap((row: unknown) => {
      if (!row || typeof row !== 'object') return [];
      const entry = row as Partial<StoredCheckout>;
      if (
        typeof entry.orderId !== 'string'
        || typeof entry.policyId !== 'string'
        || !entry.order
        || !entry.policy
      ) return [];
      return [{
        ...entry,
        claims: Array.isArray(entry.claims) ? entry.claims : [],
        savedAt: entry.savedAt || new Date().toISOString(),
      } as StoredCheckout];
    });
  } catch {
    return [];
  }
}

export function saveCheckout(order: OrderDto, policy: PolicyDto): void {
  const history = readOrderHistory().filter((entry) => entry.orderId !== order.id);
  history.unshift({
    orderId: order.id,
    policyId: policy.id,
    order,
    policy,
    claims: [],
    savedAt: new Date().toISOString(),
  });
  writeOrderHistory(history);
}

export function saveDemoClaim(
  policyId: string,
  eventName: string,
  response: DemoClaimResponseDto,
  uiClaim?: Claim,
): void {
  const history = readOrderHistory();
  const entry = history.find((row) => row.policyId === policyId);
  if (!entry) return;

  entry.claims.unshift({ eventName, response, ...(uiClaim ? { uiClaim } : {}) });
  entry.claims = entry.claims.slice(0, 50);
  writeOrderHistory(history);
}

export function replaceSavedClaim(policyId: string, claimId: string, uiClaim: Claim): void {
  const history = readOrderHistory();
  const entry = history.find((row) => row.policyId === policyId);
  if (!entry) return;

  const savedClaim = entry.claims.find((item) => item.response.claim_id === claimId || item.response.claim.id === claimId);
  if (!savedClaim) return;
  savedClaim.uiClaim = uiClaim;
  writeOrderHistory(history);
}

export async function refreshOrderHistory(): Promise<StoredCheckout[]> {
  const history = readOrderHistory();
  const refreshed = await Promise.all(history.map(async (entry) => {
    try {
      const policy = await getPolicy(entry.policyId);
      return { ...entry, policy };
    } catch {
      // Keep the last checkout response available if the API is temporarily offline.
      return entry;
    }
  }));
  writeOrderHistory(refreshed);
  return refreshed;
}

export function toUiPolicy(entry: StoredCheckout): Policy {
  const item = entry.order.items[0];
  const status = entry.policy.status === 'issued' ? 'active' : entry.policy.status;

  return {
    id: entry.policy.id,
    orderId: entry.order.id,
    policyNumber: entry.policy.policy_number,
    productId: item?.product_id || '',
    productName: item?.name || 'Застрахованное устройство',
    productPrice: item?.unit_price ?? entry.order.items_total,
    insurancePrice: entry.policy.premium,
    quantity: item?.quantity ?? 1,
    status,
    createdAt: entry.policy.issued_at || entry.order.created_at || entry.savedAt,
    startsAt: entry.policy.starts_at,
    endsAt: entry.policy.ends_at,
    coverageAmount: entry.policy.coverage_amount,
    termsVersion: entry.policy.terms_version,
  };
}

export function toUiClaim(
  policyId: string,
  eventName: string,
  response: DemoClaimResponseDto,
): Claim {
  const claim = response.claim;
  const rawVerdict = String(response.verdict || claim.verdict).toLowerCase();
  const paid = ['paid', 'approved', 'accepted', 'payout', 'выплата', 'оплата'].includes(rawVerdict);
  const amount = Number(response.amount_rub ?? claim.amount_rub ?? response.amount ?? claim.amount ?? 0);
  const clauseText = claim.clause_text || '';
  const citation = response.citation || claim.citation || '';
  const quote = [citation, clauseText && !clauseText.includes(citation) ? clauseText : '']
    .filter(Boolean)
    .join(': ') || 'Ссылка на пункт условий не возвращена.';

  return {
    id: response.claim_id || claim.id,
    policyId: response.policy_id || policyId,
    eventCode: claim.risk_code,
    eventName,
    quote,
    verdict: paid ? 'Выплата' : 'Отказ',
    payoutAmount: Number.isFinite(amount) ? amount : 0,
    createdAt: claim.occurred_at || claim.created_at || new Date().toISOString(),
    clauseId: response.clause_id || claim.clause_id,
  };
}
