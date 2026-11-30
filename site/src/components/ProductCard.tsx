

import { Star, ShoppingCart, AlertTriangle } from 'lucide-react';
import type { Product } from '@/types';
import { formatMoney } from '@/data';
import { Badge, Button, Card } from './ui';
import { useCart, useToast } from '@/store';

export function ProductCard({ product }: { product: Product }) {
  const { add } = useCart();
  const { push } = useToast();

  return (
    <Card className="group flex flex-col overflow-hidden transition-shadow hover:shadow-[0_16px_40px_rgba(15,23,42,0.12)]">
      <div className="relative aspect-square overflow-hidden bg-slate-100">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={product.image}
          alt={product.name}
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
          loading="lazy"
        />
        {product.badge && (
          <Badge tone="emerald" className="absolute left-3 top-3 bg-white/95 shadow">
            {product.badge}
          </Badge>
        )}
        <span className="absolute right-3 top-3 flex items-center gap-1 rounded-full bg-white/95 px-2 py-1 text-xs font-bold text-slate-800 shadow">
          <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
          {product.rating.toFixed(1)}
        </span>
      </div>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <div>
          <Badge tone="slate">{product.category}</Badge>
          <h3 className="mt-2 text-[15px] font-bold leading-snug text-slate-900">{product.name}</h3>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">{product.description}</p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {product.risks.map((r) => (
            <span
              key={r}
              className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-800"
            >
              <AlertTriangle className="h-3 w-3" />
              {r}
            </span>
          ))}
        </div>

        <div className="mt-auto flex items-end justify-between gap-2 pt-1">
          <div>
            {product.oldPrice && (
              <p className="text-xs text-slate-400 line-through">{formatMoney(product.oldPrice)}</p>
            )}
            <p className="text-lg font-extrabold text-slate-900">{formatMoney(product.price)}</p>
          </div>
          <Button
            size="sm"
            onClick={() => {
              add(product);
              push('Добавлено в корзину', product.name);
            }}
          >
            <ShoppingCart className="h-4 w-4" />
            В корзину
          </Button>
        </div>
      </div>
    </Card>
  );
}
