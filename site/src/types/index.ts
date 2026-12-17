export type ProductCategory = 'Смартфон' | 'Ноутбук' | 'Наушники' | 'Электроника';

export interface Product {
  id: string;
  name: string;
  price: number;
  oldPrice?: number;
  category: ProductCategory;
  image: string;
  risks: string[];
  rating?: number;
  badge?: string;
  description: string;
}

export interface CartItem {
  id: string;
  product: Product;
  quantity: number;
  unitPrice: number;
  lineTotal: number;
  hasInsurance: boolean;
}

export interface Policy {
  id: string;
  orderId: string;
  policyNumber?: string | null;
  productId: string;
  productName: string;
  productPrice: number;
  insurancePrice: number;
  quantity: number;
  status: string;
  createdAt: string;
  startsAt?: string;
  endsAt?: string;
  coverageAmount?: number;
  termsVersion?: string;
}

export interface Claim {
  id: string;
  policyId: string;
  eventCode: string;
  eventName: string;
  quote: string;
  verdict: 'Выплата' | 'Отказ';
  payoutAmount: number;
  createdAt: string;
  clauseId?: string | null;
  occurredAt?: string;
  damageAmount?: string;
  payoutPercent?: number;
  maxSum?: number;
}

export type View = 'catalog' | 'cart' | 'policies' | 'admin';
