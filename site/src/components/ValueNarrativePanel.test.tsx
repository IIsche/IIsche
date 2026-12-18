// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getValueNarrative, ShopApiError, type ValueNarrativeResponseDto } from '@/api/shopApi';
import { ValueNarrativePanel } from './ValueNarrativePanel';

const { pushToast } = vi.hoisted(() => ({ pushToast: vi.fn() }));

vi.mock('@/store', () => ({ useToast: () => ({ push: pushToast }) }));

vi.mock('@/api/shopApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/shopApi')>();
  return { ...actual, getValueNarrative: vi.fn() };
});

const NARRATIVE: ValueNarrativeResponseDto = {
  narrative: {
    headline: 'Смартфон защищён за 2 700 ₽ в год',
    why_it_matters: [{ text: 'При падении — до 39 500 ₽ по clause_id=COVERAGE-1.', clause_id: 'COVERAGE-1' }],
    scenarios: [{
      risk_code: 'FALL',
      title: 'Уронили телефон (риск FALL)',
      max_payout_rub: 39_500,
      text: '80% от цены устройства по clause_id=COVERAGE-1.',
      clause_id: 'COVERAGE-1',
    }],
    honest_exclusions: [{ text: 'Кража на улице не покрывается. clause_id=EXCLUSION-7', clause_id: 'EXCLUSION-7' }],
    premium_rub: 2_700,
    coverage_amount_rub: 50_000,
    clause_ids: ['COVERAGE-1', 'EXCLUSION-7'],
  },
};

beforeEach(() => {
  vi.mocked(getValueNarrative).mockReset();
  pushToast.mockReset();
});

afterEach(() => {
  cleanup();
});

describe('ValueNarrativePanel', () => {
  it('renders scenarios and honest exclusions without internal clause IDs', async () => {
    vi.mocked(getValueNarrative).mockResolvedValue(NARRATIVE);
    const onGoCatalog = vi.fn();

    render(
      <ValueNarrativePanel
        cartId="cart-narrative-ui"
        itemCount={1}
        itemsKey="phone-1:1"
        offerNarrative={null}
        onGoCatalog={onGoCatalog}
      />,
    );

    expect(screen.getByRole('status', { name: 'Загружаем объяснение защиты' })).toBeInTheDocument();
    expect(await screen.findByText(NARRATIVE.narrative.headline)).toBeInTheDocument();
    expect(screen.getByText(/Честные исключения/)).toBeInTheDocument();
    expect(screen.getByText('Кража на улице не покрывается.')).not.toBeVisible();
    expect(screen.getByText('При падении — до 39 500 ₽.')).toBeInTheDocument();
    expect(screen.getByText('Уронили телефон').parentElement).toHaveTextContent(/до\s39\s500 ₽/);
    expect(screen.getByText('80% от цены устройства.')).toBeInTheDocument();
    expect(screen.queryByText(/clause_id|COVERAGE-1|EXCLUSION-7|риск FALL/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Показать все условия' }));
    expect(screen.getByText('Кража на улице не покрывается.')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Скрыть подробности' })).toHaveAttribute('aria-expanded', 'true');
    expect(getValueNarrative).toHaveBeenCalledWith('cart-narrative-ui');
    expect(onGoCatalog).not.toHaveBeenCalled();
  });

  it('limits initial conditions to three highlights and expands the full list on request', async () => {
    const detailedResponse: ValueNarrativeResponseDto = {
      narrative: {
        ...NARRATIVE.narrative,
        why_it_matters: Array.from({ length: 5 }, (_, index) => ({
          text: `Польза ${index + 1}`,
          clause_id: `COVERAGE-${index + 1}`,
        })),
        scenarios: Array.from({ length: 5 }, (_, index) => ({
          risk_code: `RISK_${index + 1}`,
          title: `Сценарий ${index + 1}`,
          max_payout_rub: 10_000 + index,
          text: `Описание сценария ${index + 1}`,
          clause_id: `COVERAGE-${index + 1}`,
        })),
        honest_exclusions: Array.from({ length: 4 }, (_, index) => ({
          text: `Исключение ${index + 1}`,
          clause_id: `EXCLUSION-${index + 1}`,
        })),
      },
    };
    vi.mocked(getValueNarrative).mockResolvedValue(detailedResponse);

    render(
      <ValueNarrativePanel
        cartId="cart-narrative-concise"
        itemCount={1}
        itemsKey="phone-1:1"
        offerNarrative={null}
        onGoCatalog={vi.fn()}
      />,
    );

    expect(await screen.findByText('Польза 1')).toBeInTheDocument();
    expect(screen.getByText('Польза 3')).toBeInTheDocument();
    expect(screen.queryByText('Польза 4')).not.toBeInTheDocument();
    expect(screen.getByText('Сценарий 3')).toBeInTheDocument();
    expect(screen.queryByText('Сценарий 4')).not.toBeInTheDocument();
    expect(screen.getByText('Исключение 1')).not.toBeVisible();

    fireEvent.click(screen.getByRole('button', { name: 'Показать все условия' }));
    expect(screen.getByText('Польза 4')).toBeInTheDocument();
    expect(screen.getByText('Сценарий 4')).toBeInTheDocument();
    expect(screen.getByText('Исключение 4')).toBeVisible();
  });

  it('redirects to the catalog and shows a toast when the API cart no longer exists', async () => {
    vi.mocked(getValueNarrative).mockRejectedValue(new ShopApiError('Not found', 404, 'CART_NOT_FOUND'));
    const onGoCatalog = vi.fn();

    render(
      <ValueNarrativePanel
        cartId="cart-narrative-missing"
        itemCount={1}
        itemsKey="phone-1:1"
        offerNarrative={null}
        onGoCatalog={onGoCatalog}
      />,
    );

    await waitFor(() => expect(onGoCatalog).toHaveBeenCalledOnce());
    expect(pushToast).toHaveBeenCalledWith('Корзина устарела', 'Корзина устарела. Обновите страницу и попробуйте снова.');
  });

  it('hides the explanation and prompts the shopper to add a product when the API cart is empty', async () => {
    vi.mocked(getValueNarrative).mockRejectedValue(new ShopApiError('Empty', 422, 'CART_IS_EMPTY'));

    render(
      <ValueNarrativePanel
        cartId="cart-narrative-empty"
        itemCount={1}
        itemsKey="phone-1:1"
        offerNarrative={null}
        onGoCatalog={vi.fn()}
      />,
    );

    await waitFor(() => expect(pushToast).toHaveBeenCalledWith(
      'Корзина пуста',
      'Добавьте товар, чтобы посмотреть условия защиты.',
    ));
    expect(screen.queryByText('Что вы получаете')).not.toBeInTheDocument();
  });

  it('shows a generic unavailable state after a 502 instead of inventing coverage', async () => {
    vi.mocked(getValueNarrative).mockRejectedValue(new ShopApiError('Unavailable', 502, 'AGENT_UNAVAILABLE'));

    render(
      <ValueNarrativePanel
        cartId="cart-narrative-502"
        itemCount={1}
        itemsKey="phone-1:1"
        offerNarrative={null}
        onGoCatalog={vi.fn()}
      />,
    );

    expect(await screen.findByText(/Подробный разбор временно недоступен/)).toBeInTheDocument();
    expect(screen.queryByText('Ошибка запроса (502).')).not.toBeInTheDocument();
  });
});
