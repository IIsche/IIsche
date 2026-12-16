// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Claim, Policy } from '@/types';
import { ShopApiError, type AppealResponseDto, type DemoClaimResponseDto, type ExplainDenialResponseDto, type OrderDto, type PolicyDto } from '@/api/shopApi';
import { ORDER_HISTORY_KEY, saveCheckout, saveDemoClaim } from '@/api/orderHistory';
import { ClaimAssistSection, ClaimFeaturePanel } from './ClaimFeatures';

const mocks = vi.hoisted(() => ({
  createClaimAssist: vi.fn(),
  createDemoClaim: vi.fn(),
  appealClaim: vi.fn(),
  getClaim: vi.fn(),
  getExplainDenial: vi.fn(),
  push: vi.fn(),
}));

vi.mock('@/api/shopApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/shopApi')>();
  return {
    ...actual,
    createClaimAssist: mocks.createClaimAssist,
    createDemoClaim: mocks.createDemoClaim,
    appealClaim: mocks.appealClaim,
    getClaim: mocks.getClaim,
    getExplainDenial: mocks.getExplainDenial,
  };
});

vi.mock('@/store', () => ({ useToast: () => ({ push: mocks.push }) }));

const POLICY_DTO: PolicyDto = {
  id: 'policy-claim-features',
  policy_number: 'LP-001',
  status: 'issued',
  premium: 1_200,
  coverage_amount: 50_000,
  starts_at: '2026-06-01T12:00:00+05:00',
  ends_at: '2027-06-01T12:00:00+05:00',
  terms_version: '1.2',
};

const ORDER_DTO: OrderDto = {
  id: 'order-claim-features',
  status: 'completed',
  items_total: 64_990,
  policy_total: 1_200,
  grand_total: 66_190,
  items: [{ product_id: 'phone-1', name: 'Pixel 10', quantity: 1, unit_price: 64_990, line_total: 64_990 }],
  created_at: '2026-06-01T12:00:00+05:00',
};

const POLICY: Policy = {
  id: POLICY_DTO.id,
  orderId: ORDER_DTO.id,
  policyNumber: 'LP-001',
  productId: 'phone-1',
  productName: 'Pixel 10',
  productPrice: 64_990,
  insurancePrice: 1_200,
  quantity: 1,
  status: 'active',
  createdAt: '2026-06-01T12:00:00+05:00',
};

const CLAIM_RESPONSE: DemoClaimResponseDto = {
  order_id: ORDER_DTO.id,
  policy_id: POLICY.id,
  claim_id: 'claim-created-1',
  verdict: 'paid',
  amount: '7500',
  amount_rub: 7_500,
  clause_id: 'COVERAGE-1',
  citation: 'П. 2.1',
  claim: {
    id: 'claim-created-1',
    policy_id: POLICY.id,
    risk_code: 'THEFT_HOME',
    verdict: 'paid',
    amount_rub: 7_500,
    citation: 'П. 2.1',
    clause_text: 'Кража из дома покрывается.',
    created_at: '2026-06-01T12:00:00+05:00',
  },
};

const DENIAL_CLAIM: Claim = {
  id: 'claim-denial-1',
  policyId: POLICY.id,
  eventCode: 'THEFT_STREET',
  eventName: 'Кража вне места хранения',
  quote: 'П. 3.4: Кража на улице не покрывается.',
  verdict: 'Отказ',
  payoutAmount: 0,
  createdAt: '2026-06-01T12:00:00+05:00',
  occurredAt: '2026-06-01T12:00:00+05:00',
  damageAmount: '10000',
};

const EXPLANATION: ExplainDenialResponseDto = {
  explanation: {
    summary: [
      { text: 'Ваш случай — THEFT_STREET.', clause_id: 'EXCLUSION-7' },
      { text: 'Кража на улице не покрывается.', clause_id: 'EXCLUSION-7' },
    ],
    clause_ids: ['EXCLUSION-7'],
    what_could_change: ['Если это произошло дома или в офисе — случай THEFT_HOME покрывается.'],
    possible_appeal: true,
  },
};

const APPEAL_RESULT: AppealResponseDto = {
  claim_id: DENIAL_CLAIM.id,
  old_verdict: 'denial',
  new_verdict: 'payout',
  old_amount_rub: 0,
  new_amount_rub: 7_500,
  clause_id: 'COVERAGE-4',
  citation: 'П. 2.4',
};

function seedCheckout() {
  localStorage.setItem(ORDER_HISTORY_KEY, '[]');
  saveCheckout(ORDER_DTO, POLICY_DTO);
}

function makeSavedClaimResponse(): DemoClaimResponseDto {
  return {
    ...CLAIM_RESPONSE,
    claim_id: DENIAL_CLAIM.id,
    verdict: 'denial',
    amount: '0',
    amount_rub: 0,
    claim: {
      ...CLAIM_RESPONSE.claim,
      id: DENIAL_CLAIM.id,
      risk_code: DENIAL_CLAIM.eventCode,
      verdict: 'denial',
      amount_rub: 0,
    },
  };
}

beforeEach(() => {
  localStorage.clear();
  mocks.createClaimAssist.mockReset();
  mocks.createDemoClaim.mockReset();
  mocks.appealClaim.mockReset();
  mocks.getClaim.mockReset();
  mocks.getExplainDenial.mockReset();
  mocks.push.mockReset();
});

afterEach(() => {
  cleanup();
});

describe('Claim Assist form', () => {
  it('resubmits the original description with a risk hint, then files the claim', async () => {
    seedCheckout();
    mocks.createClaimAssist
      .mockResolvedValueOnce({
        assist: {
          risk_code: null,
          risk_name: null,
          verdict: null,
          amount_rub: null,
          message: 'Кража произошла дома/в офисе или на улице?',
          clarifying_question: 'Кража произошла дома/в офисе или на улице?',
          candidate_risk_codes: ['THEFT_HOME', 'THEFT_STREET'],
        },
      })
      .mockResolvedValueOnce({
        assist: {
          risk_code: 'THEFT_HOME',
          risk_name: 'Кража из дома или офиса',
          verdict: 'payout',
          amount_rub: 7_500,
          citation: 'П. 2.1',
          clause_text: 'Кража из дома покрывается.',
          message: 'Случай покрыт. Ожидаемая выплата: 7 500 ₽.',
          breakdown: [{ step: 'limit', formula: 'min(7500, 50000)', value: '7500.00' }],
          clarifying_question: null,
          candidate_risk_codes: [],
        },
      });
    mocks.createDemoClaim.mockResolvedValue(CLAIM_RESPONSE);
    const onClaimCreated = vi.fn();

    render(<ClaimAssistSection policy={POLICY} orderId={ORDER_DTO.id} onClaimCreated={onClaimCreated} />);
    fireEvent.change(screen.getByLabelText('Что произошло?'), { target: { value: 'украли телефон' } });
    fireEvent.change(screen.getByLabelText('Дата события'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText(/Сумма ущерба/), { target: { value: '10000' } });
    fireEvent.click(screen.getByRole('button', { name: 'Проверить случай' }));

    expect(await screen.findByText('Кража произошла дома/в офисе или на улице?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Дом / офис' }));
    expect(await screen.findByText('Случай покрыт. Ожидаемая выплата: 7 500 ₽.')).toBeInTheDocument();
    expect(screen.getAllByText('7 500 ₽', { selector: 'p' })).toHaveLength(2);

    expect(mocks.createClaimAssist).toHaveBeenNthCalledWith(1, {
      policy_id: POLICY.id,
      user_description: 'украли телефон',
      occurred_at: '2026-06-01T12:00:00+05:00',
      damage_amount: '10000',
      risk_code_hint: null,
    });
    expect(mocks.createClaimAssist).toHaveBeenNthCalledWith(2, {
      policy_id: POLICY.id,
      user_description: 'украли телефон',
      occurred_at: '2026-06-01T12:00:00+05:00',
      damage_amount: '10000',
      risk_code_hint: 'THEFT_HOME',
    });

    fireEvent.click(screen.getByRole('button', { name: 'Подать заявление' }));
    await waitFor(() => expect(onClaimCreated).toHaveBeenCalledOnce());
    expect(mocks.createDemoClaim).toHaveBeenCalledWith({
      order_id: ORDER_DTO.id,
      risk_code: 'THEFT_HOME',
      damage_amount: '10000',
      description: 'украли телефон',
    });
    expect(onClaimCreated.mock.calls[0][0]).toMatchObject({
      id: CLAIM_RESPONSE.claim_id,
      eventCode: 'THEFT_HOME',
      damageAmount: '10000',
      occurredAt: '2026-06-01T12:00:00+05:00',
    });
  });

  it('shows API error details when Claim Assist fails', async () => {
    mocks.createClaimAssist.mockRejectedValue(new ShopApiError(
      'Некорректные данные',
      422,
      'VALIDATION_ERROR',
      { agent_error: 'Неизвестный risk_code: FALL' },
    ));

    render(<ClaimAssistSection policy={POLICY} orderId={ORDER_DTO.id} onClaimCreated={vi.fn()} />);
    fireEvent.change(screen.getByLabelText('Что произошло?'), { target: { value: 'телефон упал' } });
    fireEvent.click(screen.getByRole('button', { name: 'Проверить случай' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Некорректные данные (Неизвестный risk_code: FALL)');
    expect(mocks.push).toHaveBeenCalledWith(
      'Не удалось проверить случай',
      'Некорректные данные (Неизвестный risk_code: FALL)',
    );
  });
});

describe('Explain Denial and Appeal', () => {
  it('shows the explanation and submits the suggested appeal, then refreshes the claim', async () => {
    seedCheckout();
    const savedResponse = makeSavedClaimResponse();
    saveDemoClaim(POLICY.id, DENIAL_CLAIM.eventName, savedResponse, DENIAL_CLAIM);
    mocks.getExplainDenial.mockResolvedValue(EXPLANATION);
    mocks.appealClaim.mockResolvedValue(APPEAL_RESULT);
    mocks.getClaim.mockResolvedValue({
      id: DENIAL_CLAIM.id,
      policy_id: POLICY.id,
      risk_code: 'THEFT_HOME',
      verdict: 'payout',
      amount_rub: 7_500,
      citation: 'П. 2.4',
      clause_text: 'Кража из дома покрывается.',
    });
    const onUpdated = vi.fn();

    render(<ClaimFeaturePanel claim={DENIAL_CLAIM} productPrice={POLICY.productPrice} onUpdated={onUpdated} />);

    expect(await screen.findByText('Кража на улице не покрывается.')).toBeInTheDocument();
    expect(screen.queryByText('EXCLUSION-7')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Оспорить' }));
    expect(screen.getByLabelText('Тип события')).toHaveValue('THEFT_HOME');
    fireEvent.change(screen.getByLabelText('Сумма ущерба, ₽'), { target: { value: '12000' } });
    fireEvent.click(screen.getByRole('button', { name: 'Пересчитать решение' }));

    expect(await screen.findByText('Решение пересмотрено')).toBeInTheDocument();
    expect(mocks.appealClaim).toHaveBeenCalledWith(DENIAL_CLAIM.id, {
      risk_code: 'THEFT_HOME',
      damage_amount: '12000',
      occurred_at: '2026-06-01T12:00:00+05:00',
    });
    expect(mocks.getClaim).toHaveBeenCalledWith(DENIAL_CLAIM.id);
    expect(onUpdated).toHaveBeenCalledWith(expect.objectContaining({
      id: DENIAL_CLAIM.id,
      verdict: 'Выплата',
      payoutAmount: 7_500,
      eventCode: 'THEFT_HOME',
    }));
    expect(screen.getByText(/П\. 2\.4/)).toBeInTheDocument();
    expect(screen.getByText('7 500 ₽')).toBeInTheDocument();
  });

  it('shows API validation details when Appeal fails', async () => {
    mocks.getExplainDenial.mockResolvedValue(EXPLANATION);
    mocks.appealClaim.mockRejectedValue(new ShopApiError(
      'Не удалось пересчитать заявление',
      422,
      'VALIDATION_ERROR',
      { agent_error: 'Неизвестный risk_code: FALL' },
    ));

    render(<ClaimFeaturePanel claim={DENIAL_CLAIM} productPrice={POLICY.productPrice} onUpdated={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Оспорить' }));
    fireEvent.click(screen.getByRole('button', { name: 'Пересчитать решение' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Не удалось пересчитать заявление (Неизвестный risk_code: FALL)',
    );
    expect(mocks.push).toHaveBeenCalledWith(
      'Не удалось пересчитать заявление',
      'Не удалось пересчитать заявление (Неизвестный risk_code: FALL)',
    );
  });

  it('shows a neutral result when an appeal leaves the denial unchanged and hides unavailable appeals', async () => {
    seedCheckout();
    mocks.getExplainDenial.mockResolvedValue(EXPLANATION);
    mocks.appealClaim.mockResolvedValue({ ...APPEAL_RESULT, new_verdict: 'denial', new_amount_rub: 0 });
    mocks.getClaim.mockResolvedValue({
      id: DENIAL_CLAIM.id,
      policy_id: POLICY.id,
      risk_code: 'THEFT_STREET',
      verdict: 'denial',
      amount_rub: 0,
    });

    render(<ClaimFeaturePanel claim={DENIAL_CLAIM} productPrice={POLICY.productPrice} onUpdated={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Оспорить' }));
    fireEvent.click(screen.getByRole('button', { name: 'Пересчитать решение' }));
    expect(await screen.findByText('По новым данным решение не изменилось')).toBeInTheDocument();

    mocks.getExplainDenial.mockResolvedValue({
      explanation: {
        summary: [{ text: 'Отказ подтверждён по условиям полиса.', clause_id: 'EXCLUSION-7' }],
        what_could_change: [],
        possible_appeal: false,
      },
    });
    cleanup();
    render(<ClaimFeaturePanel claim={DENIAL_CLAIM} productPrice={POLICY.productPrice} onUpdated={vi.fn()} />);
    expect(await screen.findByText('Отказ подтверждён по условиям полиса.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Оспорить' })).not.toBeInTheDocument();
  });
});
