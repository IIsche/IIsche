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
    expect(new Headers(init?.headers).get('Idempotency-Key')).toBe('checkout-key-123');
    expect(JSON.parse(String(init?.body))).toEqual(requestBody);
  });

  it('preserves typed HTTP error details and maps known errors to a readable message', async () => {
    fetchMock.mockResolvedValue(jsonResponse({
      code: 'AGENT_UNAVAILABLE',
      message: 'Agent is not available',
      details: { request_id: 'request-42' },
    }, 503));

    const error = await getProducts().catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(ShopApiError);
    if (!(error instanceof ShopApiError)) throw error;
    expect(error.status).toBe(503);
    expect(error.code).toBe('AGENT_UNAVAILABLE');
    expect(error.details).toEqual({ request_id: 'request-42' });
    expect(getApiErrorMessage(error)).toBe('ИИ-агент временно недоступен. Попробуйте ещё раз чуть позже.');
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

  it('encodes product IDs for coverage requests', async () => {
    const coverage = { insurance_product_id: 'cover-1' };
    fetchMock.mockResolvedValue(jsonResponse(coverage));

    await expect(getProductCoverage('phone/one')).resolves.toEqual(coverage);
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/products/phone%2Fone/coverage');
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
