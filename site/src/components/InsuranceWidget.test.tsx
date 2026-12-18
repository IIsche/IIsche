// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Product } from '@/types';
import { useToast } from '@/store';
import { getProductCoverage, labelRisk, type CoverageDto } from '@/api/shopApi';
import { InsuranceWidget } from './InsuranceWidget';

vi.mock('@/store', () => ({ useToast: vi.fn() }));
vi.mock('@/api/shopApi', () => ({
  getApiErrorMessage: vi.fn(() => 'Shop API временно недоступен'),
  getProductCoverage: vi.fn(),
  labelRisk: vi.fn(() => 'Падение устройства'),
}));

const PRODUCT: Product = {
  id: 'phone-percent',
  name: 'Pixel 10',
  price: 64_990,
  category: 'Смартфон',
  image: '/images/product-phone.svg',
  risks: ['Падение устройства'],
  description: 'Тестовый смартфон',
};

const COVERAGE: CoverageDto = {
  insurance_product_id: 'cover-percent',
  insurance_product_name: 'Защита устройства',
  premium_percent: 3,
  coverage_amount: 50_000,
  coverage_period_days: 365,
  terms_version: '1.2',
  summary: ['Падение устройства покрывается.'],
  clauses: [{
    clause_id: 'coverage-fall',
    type: 'coverage',
    risk_code: 'FALL',
    payout_percent: 80,
    citation: 'П. 2.1',
    text: 'Случайное падение устройства.',
  }],
};

beforeEach(() => {
  vi.mocked(useToast).mockReturnValue({ push: vi.fn() } as ReturnType<typeof useToast>);
  vi.mocked(getProductCoverage).mockReset();
  vi.mocked(getProductCoverage).mockResolvedValue(COVERAGE);
  vi.mocked(labelRisk).mockReturnValue('Падение устройства');
});

afterEach(() => {
  cleanup();
});

describe('InsuranceWidget percentage units', () => {
  it('shows the payout percentage with a percent sign in the coverage details', async () => {
    render(
      <InsuranceWidget
        product={PRODUCT}
        hasInsurance={false}
        onToggle={vi.fn()}
        onBuy={vi.fn()}
        buying={false}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Почему это выгодно?' }));

    expect(await screen.findByText('Выплата 80%')).toBeInTheDocument();
    expect(screen.getByText(/Расчётная ставка премии — 3% от цены товара/)).toBeInTheDocument();
  });
});
