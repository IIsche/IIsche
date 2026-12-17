import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  addCartItem,
  appealClaim,
  checkout,
  createClaimAssist,
  createInsuranceOffer,
  getApiErrorMessage,
  getClaim,
  getExplainDenial,
  getPolicyReceipt,
  getProductCoverage,
  getProducts,
  getValueNarrative,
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

  it('preserves validation details from the agent and uses a generic fallback without them', () => {
    const withAgentDetail = new ShopApiError(
      'Некорректные данные',
      422,
      'VALIDATION_ERROR',
      { agent_error: 'Неизвестный risk_code: FALL' },
    );
    const withoutAgentDetail = new ShopApiError('Validation failed', 422, 'HTTP_422');

    expect(getApiErrorMessage(withAgentDetail)).toBe('Некорректные данные (Неизвестный risk_code: FALL)');
    expect(getApiErrorMessage(withoutAgentDetail)).toBe('Проверьте введённые данные и статус полиса.');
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

  it('caches Value Narrative by cart and invalidates it after cart changes and an offer', async () => {
    const narrative = (headline: string) => ({
      narrative: {
        headline,
        why_it_matters: [],
        scenarios: [],
        honest_exclusions: [],
        premium_rub: 1_200,
        coverage_amount_rub: 50_000,
      },
    });
    fetchMock
      .mockResolvedValueOnce(jsonResponse(narrative('До оффера')))
      .mockResolvedValueOnce(jsonResponse({ cart: { id: 'cart-narrative' } }))
      .mockResolvedValueOnce(jsonResponse(narrative('После изменения корзины')))
      .mockResolvedValueOnce(jsonResponse({ offer: { id: 'offer-1' }, cart_total_with_insurance: 1_200 }))
      .mockResolvedValueOnce(jsonResponse(narrative('После оффера')));

    await expect(getValueNarrative('cart-narrative')).resolves.toMatchObject({ narrative: { headline: 'До оффера' } });
    await getValueNarrative('cart-narrative');
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/carts/cart-narrative/value-narrative');
    expect(fetchMock.mock.calls[0][1]?.method).toBe('POST');
    expect(fetchMock.mock.calls[0][1]?.body).toBeUndefined();

    await addCartItem('cart-narrative', 'phone-1');
    await expect(getValueNarrative('cart-narrative')).resolves.toMatchObject({
      narrative: { headline: 'После изменения корзины' },
    });
    await createInsuranceOffer('cart-narrative');
    await expect(getValueNarrative('cart-narrative')).resolves.toMatchObject({ narrative: { headline: 'После оффера' } });
    expect(fetchMock).toHaveBeenCalledTimes(5);
  });

  it('caches Policy Receipt responses regardless of whether Shop used its fallback', async () => {
    const response = {
      receipt: {
        headline: 'Полис активен',
        thanks_line: 'Спасибо за покупку',
        covered_now: [],
        how_to_claim: [],
        important_deadline: 'Полис действует до 2027-01-01',
      },
      source: 'fallback',
      fallback: true,
    };
    fetchMock.mockResolvedValue(jsonResponse(response));

    await expect(getPolicyReceipt('policy-receipt-cache')).resolves.toEqual(response);
    await expect(getPolicyReceipt('policy-receipt-cache')).resolves.toEqual(response);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/policies/policy-receipt-cache/receipt');
    expect(fetchMock.mock.calls[0][1]?.method).toBeUndefined();
  });

  it('sends Claim Assist data as strings and does not cache user-entered requests', async () => {
    const body = {
      policy_id: 'policy-assist',
      user_description: 'украли телефон',
      occurred_at: '2026-06-01T12:00:00+05:00',
      damage_amount: '10000.50',
      risk_code_hint: null,
    };
    fetchMock.mockResolvedValue(jsonResponse({ assist: { risk_code: null, verdict: null, message: 'Уточните' } }));

    await createClaimAssist(body);
    await createClaimAssist(body);

    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/claim-assist');
    expect(init?.method).toBe('POST');
    expect(JSON.parse(String(init?.body))).toEqual(body);
  });

  it('invalidates cached claims and denial explanations after an appeal', async () => {
    const explanation = { explanation: { summary: [], what_could_change: [], possible_appeal: true } };
    const oldClaim = { claim: { id: 'claim-appeal-cache', policy_id: 'policy-1', risk_code: 'THEFT_STREET', verdict: 'denial' } };
    const newClaim = { claim: { id: 'claim-appeal-cache', policy_id: 'policy-1', risk_code: 'THEFT_HOME', verdict: 'payout', amount_rub: 7_500 } };
    const body = { risk_code: 'THEFT_HOME', damage_amount: '10000', occurred_at: '2026-06-01T12:00:00+05:00' };
    const result = {
      claim_id: 'claim-appeal-cache',
      old_verdict: 'denial',
      new_verdict: 'payout',
      old_amount_rub: 0,
      new_amount_rub: 7_500,
      clause_id: 'COVERAGE-4',
      citation: 'П. 2.4',
    };
    fetchMock
      .mockResolvedValueOnce(jsonResponse(explanation))
      .mockResolvedValueOnce(jsonResponse(oldClaim))
      .mockResolvedValueOnce(jsonResponse(result))
      .mockResolvedValueOnce(jsonResponse(newClaim))
      .mockResolvedValueOnce(jsonResponse(explanation));

    await getExplainDenial('claim-appeal-cache');
    await getExplainDenial('claim-appeal-cache');
    await getClaim('claim-appeal-cache');
    await appealClaim('claim-appeal-cache', body);
    await expect(getClaim('claim-appeal-cache')).resolves.toMatchObject({ risk_code: 'THEFT_HOME' });
    await getExplainDenial('claim-appeal-cache');

    expect(fetchMock).toHaveBeenCalledTimes(5);
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/claims/claim-appeal-cache/explain');
    expect(fetchMock.mock.calls[0][1]?.method).toBe('POST');
    expect(fetchMock.mock.calls[0][1]?.body).toBeUndefined();
    expect(fetchMock.mock.calls[2][0]).toBe('/api/v1/claims/claim-appeal-cache/appeal');
    expect(JSON.parse(String(fetchMock.mock.calls[2][1]?.body))).toEqual(body);
    expect(fetchMock.mock.calls[3][0]).toBe('/api/v1/claims/claim-appeal-cache');
    expect(fetchMock.mock.calls[4][0]).toBe('/api/v1/claims/claim-appeal-cache/explain');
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
