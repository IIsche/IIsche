import type { InsuranceEvent, Product } from '@/types';

export const INSURANCE_RATE = 0.06;

export function insurancePriceFor(price: number): number {
  return Math.round(price * INSURANCE_RATE);
}

export function formatMoney(value: number): string {
  return new Intl.NumberFormat('ru-RU').format(value) + ' ₽';
}

export const PRODUCTS: Product[] = [
  {
    id: 'phone-1',
    name: 'Смартфон Nova X5 Pro 256 ГБ',
    price: 89990,
    oldPrice: 99990,
    category: 'Смартфон',
    image: 'https://placehold.co/600x600/e2e8f0/475569?text=Smartphone',
    risks: ['Хрупкий экран', 'Попадание влаги', 'Падение с высоты'],
    rating: 4.9,
    badge: 'Хит продаж',
    description: '6,7" AMOLED 120 Гц, камера 108 Мп, титановый корпус.',
  },
  {
    id: 'phone-2',
    name: 'Смартфон Aura Lite 128 ГБ',
    price: 42990,
    category: 'Смартфон',
    image:
      'https://placehold.co/600x600/e2e8f0/475569?text=Smartphone',
    risks: ['Хрупкий экран', 'Царапины корпуса'],
    rating: 4.7,
    description: 'Лёгкий корпус, батарея 5000 мА·ч, быстрая зарядка 65 Вт.',
  },
  {
    id: 'phone-3',
    name: 'Смартфон Pixel Fold 512 ГБ',
    price: 149990,
    oldPrice: 169990,
    category: 'Смартфон',
    image:
      'https://placehold.co/600x600/e2e8f0/475569?text=Smartphone',
    risks: ['Складной экран', 'Попадание влаги', 'Падение с высоты'],
    rating: 4.8,
    badge: 'Флагман',
    description: 'Складной AMOLED, стилус в комплекте, спутниковая связь.',
  },
  {
    id: 'laptop-1',
    name: 'Ноутбук Aero 14" M3 16/512',
    price: 159990,
    category: 'Ноутбук',
    image: 'https://placehold.co/600x600/e2e8f0/475569?text=Laptop',
    risks: ['Попадание жидкости', 'Механические повреждения'],
    rating: 4.9,
    badge: 'Выбор редакции',
    description: 'Алюминиевый корпус 1,2 кг, до 18 часов без розетки.',
  },
  {
    id: 'laptop-2',
    name: 'Ноутбук WorkStation 16" RTX',
    price: 219990,
    oldPrice: 249990,
    category: 'Ноутбук',
    image: 'https://placehold.co/600x600/e2e8f0/475569?text=Laptop',
    risks: ['Попадание жидкости', 'Кража из офиса'],
    rating: 4.8,
    description: 'Для монтажа и 3D: RTX-графика, 32 ГБ RAM, OLED 4K.',
  },
  {
    id: 'laptop-3',
    name: 'Ноутбук Air 13" 8/256',
    price: 79990,
    category: 'Ноутбук',
    image:
      'https://placehold.co/600x600/e2e8f0/475569?text=Laptop',
    risks: ['Хрупкий экран', 'Падение с высоты'],
    rating: 4.6,
    description: 'Компактный и тихий — для учёбы и поездок.',
  },
  {
    id: 'head-1',
    name: 'Наушники SoundMax ANC',
    price: 24990,
    oldPrice: 29990,
    category: 'Наушники',
    image: 'https://placehold.co/600x600/e2e8f0/475569?text=Headphones',
    risks: ['Потеря одного наушника', 'Попадание влаги'],
    rating: 4.8,
    badge: 'Хит продаж',
    description: 'Шумоподавление −42 дБ, 40 часов работы, Bluetooth 5.3.',
  },
  {
    id: 'head-2',
    name: 'Наушники Buds Air Pro',
    price: 12990,
    category: 'Наушники',
    image:
      'https://placehold.co/600x600/e2e8f0/475569?text=Headphones',
    risks: ['Утеря устройства', 'Попадание влаги'],
    rating: 4.5,
    description: 'Компактные вкладыши, беспроводная зарядка, IPX5.',
  },
  {
    id: 'head-3',
    name: 'Наушники Studio One',
    price: 34990,
    category: 'Наушники',
    image:
      'https://placehold.co/600x600/e2e8f0/475569?text=Headphones',
    risks: ['Механические повреждения', 'Кража из дома'],
    rating: 4.7,
    description: 'Студийный звук, складная конструкция, чехол в комплекте.',
  },
];

export const INSURANCE_EVENTS: InsuranceEvent[] = [
  {
    id: 1,
    code: 'FALL',
    name: 'Падение устройства',
    isCovered: true,
    quote: 'П. 2.1: Повреждение устройства в результате падения с высоты',
    payoutPercent: 80,
    maxSum: 50000,
  },
  {
    id: 2,
    code: 'WATER',
    name: 'Попадание жидкости',
    isCovered: true,
    quote: 'П. 2.2: Повреждение в результате попадания жидкости',
    payoutPercent: 70,
    maxSum: 50000,
  },
  {
    id: 3,
    code: 'MECHANICAL',
    name: 'Механическое повреждение',
    isCovered: true,
    quote: 'П. 2.3: Механическое повреждение корпуса или экрана',
    payoutPercent: 60,
    maxSum: 30000,
  },
  {
    id: 4,
    code: 'THEFT_HOME',
    name: 'Кража из места хранения',
    isCovered: true,
    quote: 'П. 2.4: Кража устройства из места хранения (дом, офис)',
    payoutPercent: 100,
    maxSum: 50000,
  },
  {
    id: 5,
    code: 'THEFT_OUTSIDE',
    name: 'Кража вне места хранения',
    isCovered: false,
    quote: 'П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается',
    payoutPercent: 0,
    maxSum: 0,
  },
  {
    id: 6,
    code: 'LOSS',
    name: 'Утеря устройства',
    isCovered: false,
    quote: 'П. 3.5: Утеря устройства не является страховым случаем',
    payoutPercent: 0,
    maxSum: 0,
  },
  {
    id: 7,
    code: 'WEAR',
    name: 'Естественный износ',
    isCovered: false,
    quote: 'П. 3.6: Естественный износ и амортизация не покрываются',
    payoutPercent: 0,
    maxSum: 0,
  },
];

export function computeVerdict(
  event: InsuranceEvent,
  productPrice: number,
): { verdict: 'Выплата' | 'Отказ'; payoutAmount: number } {
  if (!event.isCovered) return { verdict: 'Отказ', payoutAmount: 0 };
  const raw = Math.round((productPrice * event.payoutPercent) / 100);
  return { verdict: 'Выплата', payoutAmount: Math.min(raw, event.maxSum) };
}

/** Ровно 3 предложения: что покрывает / что не покрывает / стоимость. */
export function explainInsurance(productName: string, price: number): string[] {
  const cost = insurancePriceFor(price);
  return [
    `Полис покрывает падение, попадание жидкости, механические повреждения и кражу из дома или офиса — самые частые риски для устройства «${productName}».`,
    'Не покрываются утеря устройства, кража вне дома и естественный износ — это честно указано в разделе исключений правил страхования.',
    `Стоимость полиса — ${formatMoney(cost)} (6% от цены устройства), а максимальная выплата достигает 50 000 ₽ в зависимости от типа события.`,
  ];
}
