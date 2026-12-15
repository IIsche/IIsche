import type { Product, ProductCategory } from '@/types';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');
const COVERAGE_REQUEST_TIMEOUT_MS = 35_000;
const COVERAGE_TIMEOUT_MESSAGE = 'Не удалось загрузить условия страхования за 35 секунд. Попробуйте ещё раз.';

interface ErrorBody {
  code?: string;
  message?: string;
  details?: Record<string, unknown>;
}

export class ShopApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(message: string, status: number, code: string, details: Record<string, unknown> = {}) {
    super(message);
    this.name = 'ShopApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export interface ProductDto {
  id: string;
  name: string;
  category: string;
  description?: string | null;
  price: number;
  currency?: string;
  image_url?: string | null;
  risk_factors?: Array<string | { code?: string; description?: string }>;
  rating?: number;
  badge?: string | null;
}

export interface CartItemDto {
  id: string;
  product_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface CartDto {
  id: string;
  status: string;
  items: CartItemDto[];
  items_total: number;
}

export interface CoverageClauseDto {
  clause_id: string;
  type?: 'coverage' | 'limit' | 'exclusion';
  rule_type?: 'coverage' | 'limit' | 'exclusion';
  risk_code?: string | null;
  payout_percent?: number | null;
  max_payout?: number | null;
  citation?: string | null;
  text?: string | null;
  clause_text?: string | null;
}

export interface CoverageDto {
  insurance_product_id: string;
  insurance_product_name: string;
  premium_rule?: string;
  premium_percent?: number;
  coverage_amount: number;
  coverage_period_days: number;
  terms_version: string;
  summary: string[];
  agent_summary?: string[];
  agent_clause_ids?: string[];
  clauses: CoverageClauseDto[];
}

export interface InsuranceOfferDto {
  id: string;
  insurance_product_id: string;
  premium: number;
  coverage_amount: number;
  coverage_period_days: number;
  terms_version: string;
  status: string;
  expires_at: string;
}

export interface InsuranceOfferResponseDto {
  offer: InsuranceOfferDto;
  cart_total_with_insurance: number;
}

export interface OrderItemDto {
  product_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface PolicyDto {
  id: string;
  policy_number?: string | null;
  status: string;
  premium: number;
  coverage_amount: number;
  starts_at: string;
  ends_at: string;
  terms_version: string;
  issued_at?: string | null;
  error_code?: string | null;
  error_message?: string | null;
}

export interface OrderDto {
  id: string;
  status: string;
  cart_id?: string;
  items_total: number;
  policy_total: number;
  grand_total: number;
  customer?: { name: string; contact: string };
  items: OrderItemDto[];
  created_at: string;
  policy?: PolicyDto | null;
}

export interface CheckoutRequestDto {
  cart_id: string;
  offer_id?: string;
  insurance_decision: 'accepted' | 'declined';
  customer: { name: string; contact: string };
}

export interface CheckoutResponseDto {
  order: OrderDto;
  policy?: PolicyDto;
}

export interface ClaimDto {
  id: string;
  policy_id: string;
  risk_code: string;
  verdict: string;
  amount?: string | number;
  amount_rub?: number;
  reason_code?: string | null;
  clause_id?: string | null;
  citation?: string | null;
  clause_text?: string | null;
  terms_version?: string;
  created_at?: string;
  occurred_at?: string;
  description?: string | null;
}

export interface DemoClaimResponseDto {
  order_id: string;
  policy_id: string;
  claim_id: string;
  verdict: string;
  amount: string | number;
  amount_rub: number;
  clause_id: string;
  citation: string;
  claim: ClaimDto;
}

export interface DemoClaimRequestDto {
  order_id: string;
  risk_code: string;
  damage_amount: string;
  description?: string;
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs?: number): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');

  const timeoutController = timeoutMs === undefined ? undefined : new AbortController();
  const timeoutId = timeoutController
    ? setTimeout(() => timeoutController.abort(), timeoutMs)
    : undefined;
  let response: Response;
  let raw: string;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      ...(timeoutController ? { signal: timeoutController.signal } : {}),
    });
    raw = await response.text();
  } catch {
    if (timeoutController?.signal.aborted) {
      throw new ShopApiError(COVERAGE_TIMEOUT_MESSAGE, 0, 'CLIENT_TIMEOUT');
    }
    throw new ShopApiError('Не удалось подключиться к магазину. Проверьте, что API запущен.', 0, 'NETWORK_ERROR');
  } finally {
    if (timeoutId !== undefined) clearTimeout(timeoutId);
  }

  let payload: unknown;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      throw new ShopApiError('Магазин вернул некорректный ответ.', response.status, 'INVALID_RESPONSE');
    }
  }

  if (!response.ok) {
    const error = payload && typeof payload === 'object' ? payload as ErrorBody : {};
    throw new ShopApiError(
      error.message || `Ошибка запроса (${response.status}).`,
      response.status,
      error.code || `HTTP_${response.status}`,
      error.details && typeof error.details === 'object' ? error.details : {},
    );
  }

  return payload as T;
}

export function getProducts(): Promise<{ items: ProductDto[] }> {
  return request('/products');
}

export async function createCart(): Promise<CartDto> {
  const result = await request<{ cart: CartDto }>('/carts', { method: 'POST' });
  return result.cart;
}

export async function getCart(cartId: string): Promise<CartDto> {
  const result = await request<{ cart: CartDto }>(`/carts/${encodeURIComponent(cartId)}`);
  return result.cart;
}

export async function addCartItem(cartId: string, productId: string, quantity = 1): Promise<CartDto> {
  const result = await request<{ cart: CartDto }>(`/carts/${encodeURIComponent(cartId)}/items`, {
    method: 'POST',
    body: JSON.stringify({ product_id: productId, quantity }),
  });
  return result.cart;
}

export async function updateCartItem(cartId: string, itemId: string, quantity: number): Promise<CartDto> {
  const result = await request<{ cart: CartDto }>(
    `/carts/${encodeURIComponent(cartId)}/items/${encodeURIComponent(itemId)}`,
    { method: 'PATCH', body: JSON.stringify({ quantity }) },
  );
  return result.cart;
}

export async function deleteCartItem(cartId: string, itemId: string): Promise<CartDto> {
  const result = await request<{ cart: CartDto }>(
    `/carts/${encodeURIComponent(cartId)}/items/${encodeURIComponent(itemId)}`,
    { method: 'DELETE' },
  );
  return result.cart;
}

export function getProductCoverage(productId: string): Promise<CoverageDto> {
  return request(`/products/${encodeURIComponent(productId)}/coverage`, {}, COVERAGE_REQUEST_TIMEOUT_MS);
}

export function createInsuranceOffer(cartId: string): Promise<InsuranceOfferResponseDto> {
  return request(`/carts/${encodeURIComponent(cartId)}/insurance-offer`, { method: 'POST' });
}

export function checkout(
  body: CheckoutRequestDto,
  idempotencyKey: string,
): Promise<CheckoutResponseDto> {
  return request('/checkout', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(body),
  });
}

export async function getOrder(orderId: string): Promise<OrderDto> {
  const result = await request<{ order: OrderDto }>(`/orders/${encodeURIComponent(orderId)}`);
  return result.order;
}

export async function getPolicy(policyId: string): Promise<PolicyDto> {
  const result = await request<{ policy: PolicyDto }>(`/policies/${encodeURIComponent(policyId)}`);
  return result.policy;
}

export function createDemoClaim(body: DemoClaimRequestDto): Promise<DemoClaimResponseDto> {
  return request('/demo/claim', { method: 'POST', body: JSON.stringify(body) });
}

const CATEGORY_LABELS: Record<string, ProductCategory> = {
  smartphone: 'Смартфон',
  smartphones: 'Смартфон',
  phone: 'Смартфон',
  phones: 'Смартфон',
  laptop: 'Ноутбук',
  laptops: 'Ноутбук',
  notebook: 'Ноутбук',
  headphones: 'Наушники',
  headphone: 'Наушники',
  audio: 'Наушники',
};

const RISK_LABELS: Record<string, string> = {
  FALL: 'Падение устройства',
  LIQUID: 'Попадание жидкости',
  WATER: 'Попадание жидкости',
  MECHANICAL: 'Механическое повреждение',
  THEFT_HOME: 'Кража из дома или офиса',
  THEFT_STREET: 'Кража вне места хранения',
  THEFT_OUTSIDE: 'Кража вне места хранения',
  LOSS: 'Утеря устройства',
  WEAR: 'Естественный износ',
  FIRE: 'Пожар',
  POWER_SURGE: 'Скачок напряжения',
  SOFTWARE: 'Программный сбой',
  NEGLIGENCE: 'Небрежное обращение',
  INTENT: 'Умышленное повреждение',
};

export function labelRisk(code: string): string {
  return RISK_LABELS[code] || code.replaceAll('_', ' ').toLowerCase();
}

export function mapProduct(dto: ProductDto): Product {
  const category = CATEGORY_LABELS[dto.category.trim().toLowerCase()] || 'Электроника';
  const risks = (dto.risk_factors || []).map((risk) => {
    if (typeof risk === 'string') return labelRisk(risk);
    return risk.description || (risk.code ? labelRisk(risk.code) : '');
  }).filter(Boolean);
  const fallbackImage = category === 'Смартфон'
    ? '/images/product-phone.svg'
    : category === 'Ноутбук'
      ? '/images/product-laptop.svg'
      : category === 'Наушники'
        ? '/images/product-headphones.svg'
        : '/images/product-phone.svg';

  return {
    id: dto.id,
    name: dto.name,
    price: Number(dto.price),
    category,
    image: fallbackImage,
    risks,
    description: dto.description || 'Электроника с возможностью оформить защиту ЛисПолис.',
    ...(typeof dto.rating === 'number' ? { rating: dto.rating } : {}),
    ...(dto.badge ? { badge: dto.badge } : {}),
  };
}

export function getApiErrorMessage(error: unknown): string {
  if (!(error instanceof ShopApiError)) return 'Не удалось выполнить запрос. Попробуйте ещё раз.';

  switch (error.code) {
    case 'AGENT_UNAVAILABLE':
      return 'ИИ-агент временно недоступен. Попробуйте ещё раз чуть позже.';
    case 'AGENT_TIMEOUT':
      return 'ИИ-агент не успел подготовить объяснение условий. Попробуйте ещё раз.';
    case 'INVALID_RESPONSE_SCHEMA':
      return 'Не удалось проверить ответ ИИ-агента. Попробуйте запросить объяснение ещё раз.';
    case 'CLIENT_TIMEOUT':
      return COVERAGE_TIMEOUT_MESSAGE;
    case 'POLICY_ISSUANCE_FAILED':
      return 'Заказ сохранён, но выпустить полис не удалось.';
    case 'OFFER_OUTDATED':
      return 'Состав корзины изменился. Запросите новое предложение по страховке.';
    case 'CART_NOT_FOUND':
      return 'Корзина устарела. Обновите страницу и попробуйте снова.';
    case 'VALIDATION_ERROR': {
      const agentError = error.details.agent_error;
      return typeof agentError === 'string' ? `${error.message} (${agentError})` : error.message;
    }
    case 'NETWORK_ERROR':
      return 'Не удалось подключиться к магазину. Проверьте доступность Shop API.';
    default:
      return error.status >= 500
        ? `Shop API временно недоступен (HTTP ${error.status}). Проверьте его доступность и повторите запрос.`
        : error.message;
  }
}
