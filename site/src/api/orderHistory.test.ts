import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Claim } from '@/types';
import {
  ORDER_HISTORY_KEY,
  readOrderHistory,
  refreshOrderHistory,
  saveCheckout,
  saveDemoClaim,
  toUiClaim,
  toUiPolicy,
} from './orderHistory';
import { getPolicy, type DemoClaimResponseDto, type OrderDto, type PolicyDto } from './shopApi';

vi.mock('./shopApi', () => ({
  getPolicy: vi.fn(),
}));

function createStorage(): Storage {
  const values = new Map<string, string>();
  return {
    get length() {
      return values.size;
    },
    clear() {
      values.clear();
    },
    getItem(key: string) {
      return values.get(String(key)) ?? null;
    },
    key(index: number) {
      return Array.from(values.keys())[index] ?? null;
    },
    removeItem(key: string) {
      values.delete(String(key));
    },
    setItem(key: string, value: string) {
      values.set(String(key), String(value));
    },
  } as Storage;
}

const ORDER: OrderDto = {
  id: 'order-1',
  status: 'completed',
  cart_id: 'cart-1',
  items_total: 64990,
  policy_total: 1299,
  grand_total: 66289,
  customer: { name: 'Demo Buyer', contact: 'demo@example.com' },
  items: [{
    product_id: 'phone-1',
    name: 'Pixel 10',
    quantity: 1,
    unit_price: 64990,
    line_total: 64990,
  }],
  created_at: '2026-12-01T10:00:00.000Z',
};

const POLICY: PolicyDto = {
  id: 'policy-1',
  policy_number: 'LP-001',
  status: 'issued',
  premium: 1299,
  coverage_amount: 50000,
  starts_at: '2026-12-01T10:00:00.000Z',
  ends_at: '2027-12-01T10:00:00.000Z',
  terms_version: '1.2',
  issued_at: '2026-12-01T10:00:00.000Z',
};

const CLAIM_RESPONSE: DemoClaimResponseDto = {
  order_id: ORDER.id,
  policy_id: POLICY.id,
  claim_id: 'claim-1',
  verdict: 'paid',
  amount: '5000.00',
  amount_rub: 5000,
  clause_id: 'clause-fall',
  citation: 'Условия, пункт 2.1',
  claim: {
    id: 'claim-1',
    policy_id: POLICY.id,
    risk_code: 'FALL',
    verdict: 'paid',
    amount_rub: 5000,
    clause_text: 'Покрывается случай случайного падения.',
    created_at: '2026-12-02T10:00:00.000Z',
  },
};

const UI_CLAIM: Claim = {
  id: 'claim-1',
  policyId: POLICY.id,
  eventCode: 'FALL',
  eventName: 'Падение устройства',
  quote: 'Условия, пункт 2.1',
  verdict: 'Выплата',
  payoutAmount: 5000,
  createdAt: '2026-12-02T10:00:00.000Z',
  clauseId: 'clause-fall',
};

let storage: Storage;
const getPolicyMock = vi.mocked(getPolicy);

beforeEach(() => {
  storage = createStorage();
  vi.stubGlobal('localStorage', storage);
  getPolicyMock.mockReset();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('order history storage', () => {
  it('stores a checkout and restores it with a timestamp and empty claims', () => {
    saveCheckout(ORDER, POLICY);

    const history = readOrderHistory();
    expect(history).toHaveLength(1);
    expect(history[0]).toMatchObject({
      orderId: ORDER.id,
      policyId: POLICY.id,
      order: ORDER,
      policy: POLICY,
      claims: [],
    });
    expect(history[0].savedAt).toBeTruthy();
    expect(JSON.parse(storage.getItem(ORDER_HISTORY_KEY) || '[]')).toHaveLength(1);
  });

  it('ignores malformed JSON and filters invalid rows from stored history', () => {
    storage.setItem(ORDER_HISTORY_KEY, '{not-json');
    expect(readOrderHistory()).toEqual([]);

    storage.setItem(ORDER_HISTORY_KEY, JSON.stringify([
      null,
      { orderId: 42, policyId: POLICY.id, order: ORDER, policy: POLICY },
      { orderId: ORDER.id, policyId: POLICY.id, order: ORDER, policy: POLICY },
    ]));

    const history = readOrderHistory();
    expect(history).toHaveLength(1);
    expect(history[0].claims).toEqual([]);
    expect(history[0].savedAt).toBeTruthy();
  });

  it('replaces a checkout with the same order ID and keeps the newest entry first', () => {
    saveCheckout(ORDER, POLICY);
    saveCheckout({ ...ORDER, status: 'updated' }, { ...POLICY, status: 'active' });
    saveCheckout({ ...ORDER, id: 'order-2' }, { ...POLICY, id: 'policy-2' });

    const history = readOrderHistory();
    expect(history.map((entry) => entry.orderId)).toEqual(['order-2', ORDER.id]);
    expect(history[1].order.status).toBe('updated');
    expect(history[1].policy.status).toBe('active');
  });

  it('caps stored checkout history at 30 entries', () => {
    for (let index = 0; index < 31; index += 1) {
      saveCheckout(
        { ...ORDER, id: `order-${index}` },
        { ...POLICY, id: `policy-${index}` },
      );
    }

    const history = readOrderHistory();
    expect(history).toHaveLength(30);
    expect(history[0].orderId).toBe('order-30');
    expect(history.at(-1)?.orderId).toBe('order-1');
  });

  it('saves demo claims only for a known policy and retains the UI claim', () => {
    saveCheckout(ORDER, POLICY);
    saveDemoClaim(POLICY.id, 'Падение устройства', CLAIM_RESPONSE, UI_CLAIM);
    saveDemoClaim('unknown-policy', 'Неизвестное событие', CLAIM_RESPONSE);

    expect(readOrderHistory()[0].claims).toEqual([{
      eventName: 'Падение устройства',
      response: CLAIM_RESPONSE,
      uiClaim: UI_CLAIM,
    }]);
  });

  it('refreshes policies from the API but keeps the last saved data while offline', async () => {
    saveCheckout(ORDER, POLICY);
    const updatedPolicy = { ...POLICY, status: 'active' };
    getPolicyMock.mockResolvedValueOnce(updatedPolicy);

    await expect(refreshOrderHistory()).resolves.toMatchObject([{ policy: updatedPolicy }]);

    getPolicyMock.mockRejectedValueOnce(new Error('API offline'));
    await expect(refreshOrderHistory()).resolves.toMatchObject([{ policy: updatedPolicy }]);
    expect(getPolicyMock).toHaveBeenCalledWith(POLICY.id);
  });
});

describe('order history UI mapping', () => {
  it('maps an issued policy and its order item into the policy view model', () => {
    saveCheckout(ORDER, POLICY);
    const entry = readOrderHistory()[0];

    expect(toUiPolicy(entry)).toEqual({
      id: POLICY.id,
      orderId: ORDER.id,
      policyNumber: POLICY.policy_number,
      productId: 'phone-1',
      productName: 'Pixel 10',
      productPrice: 64990,
      insurancePrice: 1299,
      quantity: 1,
      status: 'active',
      createdAt: POLICY.issued_at,
      startsAt: POLICY.starts_at,
      endsAt: POLICY.ends_at,
      coverageAmount: POLICY.coverage_amount,
      termsVersion: POLICY.terms_version,
    });
  });

  it('maps claim verdict, payout and contract citation into the UI model', () => {
    expect(toUiClaim(POLICY.id, 'Падение устройства', CLAIM_RESPONSE)).toEqual({
      id: 'claim-1',
      policyId: POLICY.id,
      eventCode: 'FALL',
      eventName: 'Падение устройства',
      quote: 'Условия, пункт 2.1: Покрывается случай случайного падения.',
      verdict: 'Выплата',
      payoutAmount: 5000,
      createdAt: '2026-12-02T10:00:00.000Z',
      clauseId: 'clause-fall',
    });
  });
});
