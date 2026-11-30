export interface Product {
  id: string;
  name: string;
  price: number;
  oldPrice?: number;
  category: 'Смартфон' | 'Ноутбук' | 'Наушники';
  image: string;
  risks: string[];
  rating: number;
  badge?: string;
  description: string;
}

export interface CartItem {
  product: Product;
  quantity: number;
  hasInsurance: boolean;
}

export interface InsuranceEvent {
  id: number;
  code: string;
  name: string;
  isCovered: boolean;
  quote: string;
  payoutPercent: number;
  maxSum: number;
}

export interface Policy {
  id: string;
  productId: string;
  productName: string;
  productPrice: number;
  insurancePrice: number;
  quantity: number;
  status: 'active' | 'closed';
  createdAt: string;
}

export interface Claim {
  id: string;
  policyId: string;
  eventCode: string;
  eventName: string;
  isCovered: boolean;
  quote: string;
  payoutPercent: number;
  maxSum: number;
  verdict: 'Выплата' | 'Отказ';
  payoutAmount: number;
  createdAt: string;
}

export type View = 'catalog' | 'cart' | 'policies' | 'admin';
