import type { Product } from '@/types';

// Only shown when the Shop API is unavailable and no successful catalog is cached.
// These IDs, prices, and descriptions are illustrative and must never be sent to checkout.
export const DEMO_PRODUCTS: Product[] = [
  {
    id: 'demo-smartphone',
    name: 'Демо-смартфон',
    price: 49990,
    category: 'Смартфон',
    image: '/images/product-phone.svg',
    risks: ['Падение устройства', 'Попадание жидкости'],
    badge: 'Демо',
    description: 'Пример товара и цены. Данные не получены от магазина.',
  },
  {
    id: 'demo-laptop',
    name: 'Демо-ноутбук',
    price: 89990,
    category: 'Ноутбук',
    image: '/images/product-laptop.svg',
    risks: ['Механическое повреждение', 'Скачок напряжения'],
    badge: 'Демо',
    description: 'Пример товара и цены. Данные не получены от магазина.',
  },
  {
    id: 'demo-headphones',
    name: 'Демо-наушники',
    price: 12990,
    category: 'Наушники',
    image: '/images/product-headphones.svg',
    risks: ['Падение устройства', 'Попадание жидкости'],
    badge: 'Демо',
    description: 'Пример товара и цены. Данные не получены от магазина.',
  },
];
