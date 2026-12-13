import { useState } from 'react';
import { AlertTriangle, Loader2, ShoppingCart, Star } from 'lucide-react';
import type { Product } from '@/types';
import { formatMoney } from '@/data';
import { getApiErrorMessage } from '@/api/shopApi';
import { Badge, Button, Card } from './ui';
import { useCart, useToast } from '@/store';

export function ProductCard({ product, canAddToCart = true }: { product: Product; canAddToCart?: boolean }) {
  const { add } = useCart();
  const { push } = useToast();
  const [adding, setAdding] = useState(false);

  return (
    <Card className="product-card group flex flex-col overflow-hidden">
      <div className="relative aspect-[1.12/1] overflow-hidden bg-[#F5F7FF]">
        <img
          src={product.image}
          alt={product.name}
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.035]"
          loading="lazy"
        />
        {product.badge && (
          <Badge tone="amber" className="absolute left-3 top-3 border border-white/70 bg-white/90 px-3 py-1.5 shadow-sm">
            {product.badge}
          </Badge>
        )}
        {typeof product.rating === 'number' && (
          <span className="absolute right-3 top-3 flex items-center gap-1 rounded-full border border-white/70 bg-white/90 px-2.5 py-1.5 text-xs font-extrabold text-[#112353] shadow-sm">
            <Star className="h-3.5 w-3.5 fill-[#FE8B2C] text-[#FE8B2C]" />
            {product.rating.toFixed(1)}
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col gap-3.5 p-4 sm:p-5">
        <div>
          <Badge tone="blue" className="px-2.5 py-1">{product.category}</Badge>
          <h3 className="mt-2.5 text-[16px] font-extrabold leading-snug text-slate-900">{product.name}</h3>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-500">{product.description}</p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {product.risks.slice(0, 3).map((risk) => (
            <span
              key={risk}
              className="inline-flex items-center gap-1 rounded-full bg-[#FFF4E8] px-2.5 py-1 text-[11px] font-bold text-[#9D5217]"
            >
              <AlertTriangle className="h-3 w-3" />
              {risk}
            </span>
          ))}
        </div>

        <div className="mt-auto flex items-end justify-between gap-2 border-t border-slate-100 pt-3">
          <div>
            {product.oldPrice && (
              <p className="text-xs font-semibold text-slate-400 line-through">{formatMoney(product.oldPrice)}</p>
            )}
            <p className="text-xl font-extrabold tracking-tight text-slate-900">{formatMoney(product.price)}</p>
          </div>
          <Button
            size="sm"
            className="px-3.5"
            disabled={adding || !canAddToCart}
            onClick={() => {
              setAdding(true);
              void add(product)
                .then(() => push('Добавлено в корзину', product.name))
                .catch((error: unknown) => push('Не удалось добавить товар', getApiErrorMessage(error)))
                .finally(() => setAdding(false));
            }}
          >
            {adding ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShoppingCart className="h-4 w-4" />}
            {canAddToCart ? 'В корзину' : 'Только просмотр'}
          </Button>
        </div>
      </div>
    </Card>
  );
}
