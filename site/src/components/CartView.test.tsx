// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CartItem, Product } from '@/types';
import { useCart, useToast } from '@/store';
import { CartView } from './CartView';
import {
  addCartItem,
  checkout,
  createCart,
  createInsuranceOffer,
  getPolicy,
  getValueNarrative,
  type CartDto,
  type InsuranceOfferResponseDto,
  type OrderDto,
  type PolicyDto,
} from '@/api/shopApi';
import { saveCheckout } from '@/api/orderHistory';

vi.mock('@/store', () => ({
  useCart: vi.fn(),
  useToast: vi.fn(),
}));

vi.mock('@/api/shopApi', () => ({
  addCartItem: vi.fn(),
  checkout: vi.fn(),
  createCart: vi.fn(),
  createInsuranceOffer: vi.fn(),
  getValueNarrative: vi.fn(async () => ({
    narrative: {
      headline: 'Защита устройства',
      why_it_matters: [],
      scenarios: [],
      honest_exclusions: [],
      premium_rub: 1000,
      coverage_amount_rub: 50000,
    },
  })),
  getApiErrorMessage: vi.fn(() => 'Shop API временно недоступен'),
  getOrder: vi.fn(),
  getPolicy: vi.fn(),
  ShopApiError: class ShopApiError extends Error {},
}));

vi.mock('@/api/orderHistory', () => ({
  saveCheckout: vi.fn(),
}));

vi.mock('./InsuranceWidget', () => ({

  InsuranceWidget: () => null,
}));

const useCartMock = vi.mocked(useCart);
const useToastMock = vi.mocked(useToast);

const PHONE: Product = {
  id: 'phone-1',
  name: 'Pixel 10',
  price: 64990,
  category: 'Смартфон',
  image: '/images/product-phone.svg',
  risks: ['Падение устройства'],
  description: 'Тестовый смартфон',
};
const LAPTOP: Product = {
  id: 'laptop-1',
  name: 'ThinkPad X1',
  price: 119990,
  category: 'Ноутбук',
  image: '/images/product-laptop.svg',
  risks: ['Падение устройства'],
  description: 'Тестовый ноутбук',
};

const ITEM: CartItem = {
  id: 'cart-item-1',
  product: PHONE,
  quantity: 1,
  unitPrice: 64990,
  lineTotal: 64990,
  hasInsurance: true,
};
const LAPTOP_ITEM: CartItem = {
  id: 'cart-item-2',
  product: LAPTOP,
  quantity: 1,
  unitPrice: 119990,
  lineTotal: 119990,
  hasInsurance: true,
};

const API_CART: CartDto = { id: 'api-cart-1', status: 'open', items: [], items_total: 0 };
const OFFER: InsuranceOfferResponseDto = {
  offer: {
    id: 'offer-1',
    insurance_product_id: 'insurance-1',
    premium: 1200,
    coverage_amount: 50000,
    coverage_period_days: 365,
    terms_version: '1.2',
    status: 'active',
    expires_at: '2027-01-01T00:00:00.000Z',
  },
  cart_total_with_insurance: 66190,
};
const POLICY: PolicyDto = {
  id: 'policy-1',
  status: 'issued',
  premium: 1200,
  coverage_amount: 50000,
  starts_at: '2026-12-01T10:00:00.000Z',
  ends_at: '2027-12-01T10:00:00.000Z',
  terms_version: '1.2',
};
const ORDER: OrderDto = {
  id: 'order-1',
  status: 'completed',
  items_total: 64990,
  policy_total: 1200,
  grand_total: 66190,
  customer: { name: 'Мария Иванова', contact: 'maria@example.com' },
  items: [{ product_id: PHONE.id, name: PHONE.name, quantity: 1, unit_price: 64990, line_total: 64990 }],
  created_at: '2026-12-01T10:00:00.000Z',
};

function makeCartState(overrides: Partial<ReturnType<typeof useCart>> = {}) {
  return {
    products: [PHONE],
    catalogLoading: false,
    catalogError: null,
    catalogSource: 'api' as const,
    catalogSavedAt: null,
    refreshCatalog: vi.fn().mockResolvedValue(undefined),
    cartId: 'cart-1',
    cartLoading: false,
    cartError: null,
    items: [],
    add: vi.fn().mockResolvedValue(undefined),
    remove: vi.fn().mockResolvedValue(undefined),
    setQty: vi.fn().mockResolvedValue(undefined),
    toggleInsurance: vi.fn(),
    clear: vi.fn().mockResolvedValue(undefined),
    count: 0,
    ...overrides,
  } as ReturnType<typeof useCart>;
}

function setup(state: ReturnType<typeof useCart> = makeCartState()) {
  useCartMock.mockReturnValue(state);
  const push = vi.fn();
  useToastMock.mockReturnValue({ push } as ReturnType<typeof useToast>);
  const onGoCatalog = vi.fn();
  const onGoPolicies = vi.fn();
  render(<CartView onGoCatalog={onGoCatalog} onGoPolicies={onGoPolicies} />);
  return { onGoCatalog, onGoPolicies, push };
}

function acceptPersonalDataConsent() {
  fireEvent.click(screen.getByRole('checkbox', { name: /Я согласен на обработку персональных данных/ }));
}

function makeNarrativeResponse(headline: string) {
  return {
    narrative: {
      headline,
      why_it_matters: [],
      scenarios: [],
      honest_exclusions: [],
      premium_rub: 1_000,
      coverage_amount_rub: 50_000,
    },
  };
}

beforeEach(() => {
  vi.mocked(createCart).mockReset();
  vi.mocked(addCartItem).mockReset();
  vi.mocked(createInsuranceOffer).mockReset();
  vi.mocked(checkout).mockReset();
  vi.mocked(getPolicy).mockReset();
  vi.mocked(getValueNarrative).mockReset();
  vi.mocked(getValueNarrative).mockResolvedValue(makeNarrativeResponse('Защита устройства'));
  vi.mocked(saveCheckout).mockReset();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('CartView', () => {
  it('shows a loading state while the remote cart is being restored', () => {
    setup(makeCartState({ cartLoading: true }));

    expect(screen.getByText(/Загружаем корзину/)).toBeInTheDocument();
  });

  it('offers navigation to the catalog when the cart is empty', () => {
    const { onGoCatalog } = setup();

    expect(screen.getByRole('heading', { name: 'Корзина пока отдыхает' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Перейти в каталог/ }));

    expect(onGoCatalog).toHaveBeenCalledOnce();
  });

  it('renders cart items and sends quantity/removal actions to the store', () => {
    const state = makeCartState({ items: [ITEM], count: 1 });
    setup(state);

    expect(screen.getByRole('heading', { name: 'Pixel 10' })).toBeInTheDocument();
    expect(screen.getByText('Товаров: 1')).toBeInTheDocument();
    expect(getValueNarrative).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Увеличить количество' }));
    expect(state.setQty).toHaveBeenCalledWith(PHONE.id, 2);

    fireEvent.click(screen.getByRole('button', { name: 'Удалить Pixel 10' }));
    expect(state.remove).toHaveBeenCalledWith(PHONE.id);
  });

  it('requires a name and a valid contact before starting checkout', () => {
    const { push } = setup(makeCartState({ items: [ITEM], count: 1 }));

    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    expect(screen.getByText('Укажите имя покупателя.')).toBeInTheDocument();
    expect(screen.getByText('Укажите email или номер телефона для связи.')).toBeInTheDocument();
    expect(screen.getByText('Подтвердите согласие на обработку персональных данных.')).toBeInTheDocument();
    expect(createCart).not.toHaveBeenCalled();
    expect(push).toHaveBeenCalledWith(
      'Проверьте данные покупателя',
      'Укажите имя и корректный контакт, а также подтвердите согласие на обработку персональных данных.',
    );
  });

  it('requires the personal-data consent before starting checkout', () => {
    setup(makeCartState({ items: [ITEM], count: 1 }));

    fireEvent.change(screen.getByLabelText('Имя и фамилия'), { target: { value: 'Мария Иванова' } });
    fireEvent.change(screen.getByLabelText('Email или телефон'), { target: { value: 'maria@example.com' } });
    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    expect(screen.getByText('Подтвердите согласие на обработку персональных данных.')).toBeInTheDocument();
    expect(createCart).not.toHaveBeenCalled();
  });

  it('rejects an invalid email or phone number without calling the API', () => {
    setup(makeCartState({ items: [ITEM], count: 1 }));

    fireEvent.change(screen.getByLabelText('Имя и фамилия'), { target: { value: 'Мария Иванова' } });
    fireEvent.change(screen.getByLabelText('Email или телефон'), { target: { value: 'not-a-contact' } });
    acceptPersonalDataConsent();
    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    expect(screen.getByText('Введите корректный email или номер телефона.')).toBeInTheDocument();
    expect(createCart).not.toHaveBeenCalled();
  });

  it('shows the confirmation with the prefetched Value Narrative after successful checkout', async () => {
    vi.mocked(createCart).mockResolvedValue(API_CART);
    vi.mocked(addCartItem).mockResolvedValue(API_CART);
    vi.mocked(createInsuranceOffer).mockResolvedValue(OFFER);
    vi.mocked(checkout).mockResolvedValue({ order: ORDER, policy: POLICY });
    vi.mocked(getPolicy).mockResolvedValue(POLICY);
    const { onGoPolicies } = setup(makeCartState({ items: [ITEM], count: 1 }));

    expect(screen.queryByRole('heading', { name: 'Что вы получаете' })).not.toBeInTheDocument();
    expect(getValueNarrative).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('Имя и фамилия'), { target: { value: '  Мария Иванова  ' } });
    fireEvent.change(screen.getByLabelText('Email или телефон'), { target: { value: ' maria@example.com ' } });
    acceptPersonalDataConsent();
    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    expect(await screen.findByRole('heading', { name: 'Заказ оформлен' })).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { name: 'Pixel 10' })).toHaveLength(2);
    const itemSectionHeading = screen.getByRole('heading', { name: 'Оформленные товары' });
    const narrativeSectionHeading = screen.getByRole('heading', { name: 'Защита по каждой покупке' });
    expect(itemSectionHeading.compareDocumentPosition(narrativeSectionHeading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(await screen.findByText('Защита устройства')).toBeInTheDocument();
    expect(getValueNarrative).toHaveBeenCalledTimes(1);
    expect(getValueNarrative).toHaveBeenCalledWith(API_CART.id);
    expect(vi.mocked(getValueNarrative).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(checkout).mock.invocationCallOrder[0],
    );
    expect(checkout).toHaveBeenCalledWith(
      expect.objectContaining({ customer: { name: 'Мария Иванова', contact: 'maria@example.com' } }),
      expect.any(String),
    );
    expect(saveCheckout).toHaveBeenCalledWith(ORDER, POLICY);
    expect(onGoPolicies).not.toHaveBeenCalled();
  });

  it('keeps the confirmation after checkout if the Value Narrative request fails', async () => {
    vi.mocked(createCart).mockResolvedValue(API_CART);
    vi.mocked(addCartItem).mockResolvedValue(API_CART);
    vi.mocked(createInsuranceOffer).mockResolvedValue(OFFER);
    vi.mocked(checkout).mockResolvedValue({ order: ORDER, policy: POLICY });
    vi.mocked(getPolicy).mockResolvedValue(POLICY);
    vi.mocked(getValueNarrative).mockRejectedValueOnce(new Error('narrative unavailable'));
    const { onGoCatalog } = setup(makeCartState({ items: [ITEM], count: 1 }));

    fireEvent.change(screen.getByLabelText('Имя и фамилия'), { target: { value: 'Мария Иванова' } });
    fireEvent.change(screen.getByLabelText('Email или телефон'), { target: { value: 'maria@example.com' } });
    acceptPersonalDataConsent();
    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    expect(await screen.findByRole('heading', { name: 'Заказ оформлен' })).toBeInTheDocument();
    expect(await screen.findByText(/Подробный разбор временно недоступен/)).toBeInTheDocument();
    expect(getValueNarrative).toHaveBeenCalledOnce();
    expect(onGoCatalog).not.toHaveBeenCalled();
  });

  it('requests and displays a separate Value Narrative for each purchased product', async () => {
    const phoneCart = { ...API_CART, id: 'narrative-cart-phone' };
    const laptopCart = { ...API_CART, id: 'narrative-cart-laptop' };
    const laptopOrder: OrderDto = {
      ...ORDER,
      id: 'order-laptop',
      items_total: LAPTOP.price,
      grand_total: LAPTOP.price + OFFER.offer.premium,
      items: [{
        ...ORDER.items[0],
        product_id: LAPTOP.id,
        name: LAPTOP.name,
        unit_price: LAPTOP.price,
        line_total: LAPTOP.price,
      }],
    };
    const laptopPolicy: PolicyDto = { ...POLICY, id: 'policy-laptop', policy_number: 'LP-LAPTOP' };
    vi.mocked(createCart).mockResolvedValueOnce(phoneCart).mockResolvedValueOnce(laptopCart);
    vi.mocked(addCartItem).mockImplementation(async (cartId) => ({ ...API_CART, id: cartId }));
    vi.mocked(createInsuranceOffer).mockResolvedValue(OFFER);
    vi.mocked(checkout)
      .mockResolvedValueOnce({ order: ORDER, policy: POLICY })
      .mockResolvedValueOnce({ order: laptopOrder, policy: laptopPolicy });
    vi.mocked(getPolicy)
      .mockResolvedValueOnce(POLICY)
      .mockResolvedValueOnce(laptopPolicy);
    vi.mocked(getValueNarrative).mockImplementation(async (cartId) => makeNarrativeResponse(`Условия ${cartId}`));
    setup(makeCartState({ items: [ITEM, LAPTOP_ITEM], count: 2 }));

    fireEvent.change(screen.getByLabelText('Имя и фамилия'), { target: { value: 'Мария Иванова' } });
    fireEvent.change(screen.getByLabelText('Email или телефон'), { target: { value: 'maria@example.com' } });
    acceptPersonalDataConsent();
    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    expect(await screen.findByRole('heading', { name: 'Заказы оформлены' })).toBeInTheDocument();
    await waitFor(() => expect(getValueNarrative).toHaveBeenCalledTimes(2));
    expect(getValueNarrative).toHaveBeenNthCalledWith(1, 'narrative-cart-phone');
    expect(getValueNarrative).toHaveBeenNthCalledWith(2, 'narrative-cart-laptop');
    expect(await screen.findByText('Условия narrative-cart-phone')).toBeInTheDocument();
    expect(await screen.findByText('Условия narrative-cart-laptop')).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { name: 'Что вы получаете' })).toHaveLength(2);
  });

  it('generates a UUID v4 idempotency key when crypto.randomUUID is unavailable', async () => {
    vi.stubGlobal('crypto', { randomUUID: undefined });
    vi.mocked(createCart).mockResolvedValue(API_CART);
    vi.mocked(addCartItem).mockResolvedValue(API_CART);
    vi.mocked(createInsuranceOffer).mockResolvedValue(OFFER);
    vi.mocked(checkout).mockResolvedValue({ order: ORDER, policy: POLICY });
    vi.mocked(getPolicy).mockResolvedValue(POLICY);
    setup(makeCartState({ items: [ITEM], count: 1 }));

    fireEvent.change(screen.getByLabelText('Имя и фамилия'), { target: { value: 'Мария Иванова' } });
    fireEvent.change(screen.getByLabelText('Email или телефон'), { target: { value: 'maria@example.com' } });
    acceptPersonalDataConsent();
    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    await screen.findByRole('heading', { name: 'Заказ оформлен' });
    expect(checkout).toHaveBeenCalledWith(
      expect.objectContaining({ customer: { name: 'Мария Иванова', contact: 'maria@example.com' } }),
      expect.stringMatching(/^lispolis-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/),
    );
  });

  it('does not report a successful checkout when the Shop API is unavailable', async () => {
    vi.mocked(createCart).mockRejectedValueOnce(new Error('connection refused'));
    const { onGoPolicies, push } = setup(makeCartState({ items: [ITEM], count: 1 }));

    fireEvent.change(screen.getByLabelText('Имя и фамилия'), { target: { value: 'Мария Иванова' } });
    fireEvent.change(screen.getByLabelText('Email или телефон'), { target: { value: '+7 (912) 345-67-89' } });
    acceptPersonalDataConsent();
    fireEvent.click(screen.getByRole('button', { name: /Оформить полисы/ }));

    await waitFor(() => expect(push).toHaveBeenCalledWith(
      'Ошибка оформления',
      'Shop API временно недоступен',
    ));
    expect(createCart).toHaveBeenCalledOnce();
    expect(onGoPolicies).not.toHaveBeenCalled();
    expect(saveCheckout).not.toHaveBeenCalled();
  });

  it('shows cart errors even when no items are available', () => {
    setup(makeCartState({ cartError: 'Корзина API недоступна' }));

    expect(screen.getByText('Корзина API недоступна')).toBeInTheDocument();
  });
});
