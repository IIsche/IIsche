// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Claim, Policy } from '@/types';
import { useToast } from '@/store';
import { createDemoClaim, getProductCoverage, getApiErrorMessage, labelRisk, type CoverageDto } from '@/api/shopApi';
import {
  refreshOrderHistory,
  saveDemoClaim,
  toUiClaim,
  toUiPolicy,
  type StoredCheckout,
} from '@/api/orderHistory';
import { AdminView } from './AdminView';

vi.mock('@/store', () => ({ useToast: vi.fn() }));
vi.mock('@/api/shopApi', () => ({
  createDemoClaim: vi.fn(),
  getApiErrorMessage: vi.fn(() => 'Shop API временно недоступен'),
  getProductCoverage: vi.fn(),
  labelRisk: vi.fn(() => 'Падение устройства'),
}));
vi.mock('@/api/orderHistory', () => ({
  refreshOrderHistory: vi.fn(),
  saveDemoClaim: vi.fn(),
  toUiClaim: vi.fn(),
  toUiPolicy: vi.fn(),
}));
vi.mock('./PoliciesView', () => ({ VerdictCard: () => null }));

const POLICY: Policy = {
  id: 'policy-1',
  orderId: 'order-1',
  productId: 'phone-1',
  productName: 'Pixel 10',
  productPrice: 50000,
  insurancePrice: 1000,
  quantity: 1,
  status: 'active',
  createdAt: '2026-12-01T10:00:00.000Z',
};

const ENTRY = {
  orderId: 'order-1',
  policyId: 'policy-1',
  order: {
    id: 'order-1',
    status: 'completed',
    items_total: 50000,
    policy_total: 1000,
    grand_total: 51000,
    items: [],
    created_at: '2026-12-01T10:00:00.000Z',
  },
  policy: {
    id: 'policy-1',
    status: 'issued',
    premium: 1000,
    coverage_amount: 50000,
    starts_at: '2026-12-01T10:00:00.000Z',
    ends_at: '2027-12-01T10:00:00.000Z',
    terms_version: '1.2',
  },
  claims: [],
  savedAt: '2026-12-01T10:00:00.000Z',
} as StoredCheckout;

const COVERAGE: CoverageDto = {
  insurance_product_id: 'cover-1',
  insurance_product_name: 'Device Cover',
  coverage_amount: 50000,
  coverage_period_days: 365,
  terms_version: '1.2',
  summary: ['Покрывается случай падения.'],
  clauses: [{
    clause_id: 'clause-fall',
    type: 'coverage',
    risk_code: 'FALL',
    citation: 'Правила, пункт 2.1',
    text: 'Случайное падение устройства.',
  }],
};

const TOAST_PUSH = vi.fn();

beforeEach(() => {
  vi.mocked(useToast).mockReturnValue({ push: TOAST_PUSH } as ReturnType<typeof useToast>);
  vi.mocked(refreshOrderHistory).mockResolvedValue([ENTRY]);
  vi.mocked(toUiPolicy).mockReturnValue(POLICY);
  vi.mocked(toUiClaim).mockReturnValue({
    id: 'claim-1',
    policyId: POLICY.id,
    eventCode: 'FALL',
    eventName: 'Падение устройства',
    quote: 'Правила, пункт 2.1',
    verdict: 'Отказ',
    payoutAmount: 0,
    createdAt: '2026-12-01T10:00:00.000Z',
  } satisfies Claim);
  vi.mocked(getProductCoverage).mockResolvedValue(COVERAGE);
  vi.mocked(createDemoClaim).mockReset();
  vi.mocked(createDemoClaim).mockRejectedValue(new Error('connection refused'));
  vi.mocked(saveDemoClaim).mockReset();
  vi.mocked(getApiErrorMessage).mockReturnValue('Shop API временно недоступен');
  vi.mocked(labelRisk).mockReturnValue('Падение устройства');
  TOAST_PUSH.mockReset();
});

afterEach(() => {
  cleanup();
});

describe('AdminView offline claim handling', () => {
  it('does not create or display a claim when the Shop API rejects the request', async () => {
    render(<AdminView />);

    const submitButton = await screen.findByRole('button', { name: 'Выдать вердикт' });
    await waitFor(() => expect(submitButton).toBeEnabled());
    fireEvent.click(submitButton);

    await waitFor(() => expect(TOAST_PUSH).toHaveBeenCalledWith(
      'Не удалось зарегистрировать случай',
      'Shop API временно недоступен',
    ));
    expect(saveDemoClaim).not.toHaveBeenCalled();
    expect(screen.queryByText('Последний вердикт')).not.toBeInTheDocument();
    expect(screen.getByText('Случаев пока нет. Зарегистрируйте первый слева.')).toBeInTheDocument();
  });
});
