import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  addCartItem,
  checkout,
  getApiErrorMessage,
  getProductCoverage,
  getProducts,
  labelRisk,
  mapProduct,
  ShopApiError,
  type CoverageDto,
} from './shopApi';

const fetchMock = vi.fn<typeof fetch>();

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  } as Response;
}

function textResponse(body: string, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => body,
  } as Response;
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal('fetch', fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('Shop API client', () => {
  it('loads products from the API and sends the JSON accept header', async () => {
    const payload = { items: [{ id: 'phone-1', name: 'Pixel 10', category: 'smartphone', price: 64990 }] };
    fetchMock.mockResolvedValue(jsonResponse(payload));

    await expect(getProducts()).resolves.toEqual(payload);

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/products');
    expect(init?.method).toBeUndefined();
    expect(init?.signal).toBeUndefined();
    expect(new Headers(init?.headers).get('Accept')).toBe('application/json');
  });

  it('encodes path parameters and sends cart item data as JSON', async () => {
    const cart = { id: 'cart-1', status: 'open', items: [], items_total: 0 };
    fetchMock.mockResolvedValue(jsonResponse({ cart }));

    await expect(addCartItem('cart / 1', 'phone/one', 2)).resolves.toEqual(cart);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/carts/cart%20%2F%201/items');
    expect(init?.method).toBe('POST');
    expect(new Headers(init?.headers).get('Accept')).toBe('application/json');
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json');
    expect(JSON.parse(String(init?.body))).toEqual({ product_id: 'phone/one', quantity: 2 });
  });

  it('sends the checkout payload and idempotency key', async () => {
    const requestBody = {
      cart_id: 'cart-1',
      offer_id: 'offer-1',
      insurance_decision: 'accepted' as const,
      customer: { name: 'Demo Buyer', contact: 'demo@example.com' },
    };
    fetchMock.mockResolvedValue(jsonResponse({ order: { id: 'order-1' } }));

    await checkout(requestBody, 'checkout-key-123');

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/checkout');
    expect(init?.method).toBe('POST');
    expect(init?.signal).toBeUndefined();
    expect(new Headers(init?.headers).get('Idempotency-Key')).toBe('checkout-key-123');
    expect(JSON.parse(String(init?.body))).toEqual(requestBody);
  });

  it('preserves typed HTTP error details and maps known errors to a readable message', async () => {
    fetchMock.mockResolvedValue(jsonResponse({
      code: 'AGENT_UNAVAILABLE',
      message: 'Agent is not available',
      details: { request_id: 'request-42' },
    }, 502));

    const error = await getProducts().catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(ShopApiError);
    if (!(error instanceof ShopApiError)) throw error;
    expect(error.status).toBe(502);
    expect(error.code).toBe('AGENT_UNAVAILABLE');
    expect(error.details).toEqual({ request_id: 'request-42' });
    expect(getApiErrorMessage(error)).toBe('ИИ-агент временно недоступен. Попробуйте ещё раз чуть позже.');
  });

  it.each([
    [408, 'AGENT_TIMEOUT', 'ИИ-агент не успел подготовить объяснение условий. Попробуйте ещё раз.'],
    [422, 'INVALID_RESPONSE_SCHEMA', 'Не удалось проверить ответ ИИ-агента. Попробуйте запросить объяснение ещё раз.'],
  ] as const)('shows a useful message for %s %s', async (status, code, expectedMessage) => {
    fetchMock.mockResolvedValue(jsonResponse({ code, message: 'Backend diagnostic' }, status));

    const error = await getProductCoverage('phone-1').catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(ShopApiError);
    if (!(error instanceof ShopApiError)) throw error;
    expect(error.status).toBe(status);
    expect(error.code).toBe(code);
    expect(getApiErrorMessage(error)).toBe(expectedMessage);
  });

  it('converts rejected fetch calls into a network error without a backend', async () => {
    fetchMock.mockRejectedValue(new TypeError('connect ECONNREFUSED'));

    const error = await getProducts().catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(ShopApiError);
    if (!(error instanceof ShopApiError)) throw error;
    expect(error.status).toBe(0);
    expect(error.code).toBe('NETWORK_ERROR');
    expect(getApiErrorMessage(error)).toContain('Shop API');
  });

  it('gives a human-readable message for an unavailable upstream API', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}, 502));

    const error = await getProducts().catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(ShopApiError);
    expect(getApiErrorMessage(error)).toBe(
      'Shop API временно недоступен (HTTP 502). Проверьте его доступность и повторите запрос.',
    );
  });

  it('reports a non-JSON API response as invalid instead of leaking a parser error', async () => {
    fetchMock.mockResolvedValue(textResponse('<html>bad gateway</html>', 502));

    const error = await getProducts().catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(ShopApiError);
    if (!(error instanceof ShopApiError)) throw error;
    expect(error.status).toBe(502);
    expect(error.code).toBe('INVALID_RESPONSE');
  });

  it('loads the coverage DTO including agent summary and clauses from the GET endpoint', async () => {
    const coverage: CoverageDto = {
      insurance_product_id: 'cover-1',
      insurance_product_name: 'Защита смартфона',
      coverage_amount: 50000,
      coverage_period_days: 365,
      terms_version: 'v1.2',
      summary: ['Базовое описание защиты.'],
      agent_summary: ['Покрывается случайное повреждение устройства.'],
      agent_clause_ids: ['A.1'],
      clauses: [{
        clause_id: 'A.1',
        type: 'coverage',
        citation: 'п. 1.1',
        text: 'Защита действует при случайном повреждении.',
      }],
    };
    fetchMock.mockResolvedValue(jsonResponse(coverage));

    await expect(getProductCoverage('phone/one')).resolves.toEqual(coverage);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/products/phone%2Fone/coverage');
    expect(init?.method).toBeUndefined();
    expect(init?.signal).toBeInstanceOf(AbortSignal);
  });

  it('aborts only coverage requests after the 35-second client timeout', async () => {
    vi.useFakeTimers();
    fetchMock.mockImplementation((_input, init) => {
      const signal = init?.signal;
      if (!signal) return Promise.reject(new Error('Coverage request should have a timeout signal'));
      return new Promise<Response>((_resolve, reject) => {
        signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
      });
    });

    const pendingRequest = getProductCoverage('phone-1');
    const errorPromise = pendingRequest.catch((error: unknown) => error);
    const signal = fetchMock.mock.calls[0][1]?.signal;
    expect(signal).toBeInstanceOf(AbortSignal);
    if (!signal) throw new Error('Expected the coverage request to provide an abort signal');

    await vi.advanceTimersByTimeAsync(34_999);
    expect(signal.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    const error = await errorPromise;

    expect(signal.aborted).toBe(true);
    expect(error).toBeInstanceOf(ShopApiError);
    if (!(error instanceof ShopApiError)) throw error;
    expect(error.code).toBe('CLIENT_TIMEOUT');
    expect(getApiErrorMessage(error)).toBe('Не удалось загрузить условия страхования за 35 секунд. Попробуйте ещё раз.');
  });
});

describe('Shop API mapping helpers', () => {
  it('maps product category and risk factor variants into the UI model', () => {
    expect(mapProduct({
      id: 'phone-1',
      name: 'Pixel 10',
      category: 'smartphone',
      price: 64990,
      description: 'A test phone',
      rating: 4.8,
      risk_factors: ['FALL', { code: 'LIQUID' }, { description: 'Кража' }],
    })).toEqual({
      id: 'phone-1',
      name: 'Pixel 10',
      price: 64990,
      category: 'Смартфон',
      image: '/images/product-phone.svg',
      risks: ['Падение устройства', 'Попадание жидкости', 'Кража'],
      description: 'A test phone',
      rating: 4.8,
    });
  });

  it('keeps unknown risk codes readable', () => {
    expect(labelRisk('SCREEN_CRACK')).toBe('screen crack');
  });
});
