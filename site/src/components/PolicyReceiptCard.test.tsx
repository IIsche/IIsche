// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getPolicy, getPolicyReceipt, type PolicyDto, type PolicyReceiptResponseDto } from '@/api/shopApi';
import { PolicyReceiptCard } from './PolicyReceiptCard';

vi.mock('@/api/shopApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/shopApi')>();
  return {
    ...actual,
    getApiErrorMessage: vi.fn(() => 'Shop API временно недоступен'),
    getPolicy: vi.fn(),
    getPolicyReceipt: vi.fn(),
  };
});

const POLICY: PolicyDto = {
  id: 'policy-1',
  status: 'issued',
  premium: 1_200,
  coverage_amount: 50_000,
  starts_at: '2026-06-01T12:00:00+05:00',
  ends_at: '2027-06-01T12:00:00+05:00',
  terms_version: '1.2',
};

const RECEIPT: PolicyReceiptResponseDto = {
  receipt: {
    headline: 'Полис активен до 2027-06-01',
    thanks_line: 'Вы защитили смартфон.',
    covered_now: [{ text: 'Падение — до 39 500 ₽.', clause_id: 'COVERAGE-1' }],
    how_to_claim: ['Опишите ситуацию и дату.', 'Дождитесь решения.'],
    important_deadline: 'Полис действует до 2027-06-01',
    clause_ids: ['COVERAGE-1'],
  },
  source: 'fallback',
  fallback: true,
};

beforeEach(() => {
  vi.mocked(getPolicy).mockReset();
  vi.mocked(getPolicyReceipt).mockReset();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe('PolicyReceiptCard', () => {
  it('renders a local fallback receipt exactly like an agent receipt and hides metadata', async () => {
    vi.mocked(getPolicyReceipt).mockResolvedValue(RECEIPT);

    render(<PolicyReceiptCard policyId={POLICY.id} initialStatus="issued" active />);

    expect(await screen.findByText('Полис активен до 01.06.2027')).toBeInTheDocument();
    expect(screen.getByText('Вы защитили смартфон.')).toBeInTheDocument();
    expect(screen.getByText('Падение — до 39 500 ₽.')).toBeInTheDocument();
    expect(screen.getByText(/Полис действует до 01\.06\.2027/)).toBeInTheDocument();
    expect(screen.queryByText(/fallback|source|COVERAGE-1/i)).not.toBeInTheDocument();
    expect(getPolicyReceipt).toHaveBeenCalledWith(POLICY.id);
    expect(getPolicy).not.toHaveBeenCalled();
  });

  it('polls once per second while issuing and loads the receipt after the policy is issued', async () => {
    vi.useFakeTimers();
    vi.mocked(getPolicy).mockResolvedValue(POLICY);
    vi.mocked(getPolicyReceipt).mockResolvedValue(RECEIPT);

    render(<PolicyReceiptCard policyId={POLICY.id} initialStatus="issuing" active />);
    expect(screen.getByText('Полис оформляется…')).toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_000);
      await Promise.resolve();
    });

    expect(getPolicy).toHaveBeenCalledOnce();
    expect(getPolicyReceipt).toHaveBeenCalledWith(POLICY.id);
    expect(screen.getByText('Полис активен до 01.06.2027')).toBeInTheDocument();
  });
});
