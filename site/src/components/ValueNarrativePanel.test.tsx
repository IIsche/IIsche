// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react';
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
    why_it_matters: [{ text: 'При падении — до 39 500 ₽.', clause_id: 'COVERAGE-1' }],
    scenarios: [{
      risk_code: 'FALL',
      title: 'Уронили телефон',
      max_payout_rub: 39_500,
      text: '80% от цены устройства.',
      clause_id: 'COVERAGE-1',
    }],
    honest_exclusions: [{ text: 'Кража на улице не покрывается.', clause_id: 'EXCLUSION-7' }],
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
    expect(screen.getByText('Честные исключения')).toBeInTheDocument();
    expect(screen.getByText('Кража на улице не покрывается.')).toBeInTheDocument();
    expect(screen.getByText('Уронили телефон').parentElement).toHaveTextContent(/до\s39\s500 ₽/);
    expect(screen.queryByText(/COVERAGE-1|EXCLUSION-7/)).not.toBeInTheDocument();
    expect(getValueNarrative).toHaveBeenCalledWith('cart-narrative-ui');
    expect(onGoCatalog).not.toHaveBeenCalled();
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
