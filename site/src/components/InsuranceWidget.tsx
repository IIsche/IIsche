

import { useEffect, useMemo, useState } from 'react';
import { ShieldCheck, Sparkles, CheckCircle2, Loader2, Send } from 'lucide-react';
import type { Product } from '@/types';
import { explainInsurance, formatMoney, insurancePriceFor } from '@/data';
import { Badge, Button, Checkbox, Dialog } from './ui';

export function InsuranceWidget({
  product,
  quantity,
  hasInsurance,
  onToggle,
  onBuy,
  buying,
}: {
  product: Product;
  quantity: number;
  hasInsurance: boolean;
  onToggle: (v: boolean) => void;
  onBuy: () => void;
  buying: boolean;
}) {
  const [askOpen, setAskOpen] = useState(false);
  const unitCost = insurancePriceFor(product.price);
  const totalCost = unitCost * quantity;
  const sentences = useMemo(() => explainInsurance(product.name, product.price), [product.name, product.price]);

  return (
    <div
      className={
        hasInsurance
          ? 'rounded-2xl border-2 border-emerald-500 bg-emerald-50/70 p-4'
          : 'rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-white p-4'
      }
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-600 text-white">
            <ShieldCheck className="h-4 w-4" />
          </span>
          <div>
            <p className="text-sm font-bold text-slate-900">Защитить покупку</p>
            <p className="text-xs text-slate-500">Микрополис на 12 месяцев · от {formatMoney(unitCost)}</p>
          </div>
        </div>
        <Badge tone="emerald">AI-советник</Badge>
      </div>

      <div className="mt-3">
        <Checkbox
          checked={hasInsurance}
          onChange={onToggle}
          label={`Добавить страхование — ${formatMoney(totalCost)}`}
          hint="Падение, жидкость, механические повреждения, кража из дома"
        />
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" onClick={() => setAskOpen(true)}>
          <Sparkles className="h-4 w-4" />
          Почему это выгодно?
        </Button>
        {hasInsurance && (
          <Button size="sm" onClick={onBuy} disabled={buying}>
            {buying ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Оформить полис
          </Button>
        )}
      </div>

      <Dialog open={askOpen} onClose={() => setAskOpen(false)} title="AI-ассистент · Страховка в один клик">
        <AssistantBody
          productName={product.name}
          sentences={sentences}
          totalCost={totalCost}
          hasInsurance={hasInsurance}
          buying={buying}
          onBuy={() => {
            if (!hasInsurance) onToggle(true);
            onBuy();
          }}
        />
      </Dialog>
    </div>
  );
}

function AssistantBody({
  productName,
  sentences,
  totalCost,
  hasInsurance,
  buying,
  onBuy,
}: {
  productName: string;
  sentences: string[];
  totalCost: number;
  hasInsurance: boolean;
  buying: boolean;
  onBuy: () => void;
}) {
  const [visible, setVisible] = useState(0);
  const [typing, setTyping] = useState(true);

  useEffect(() => {
    setVisible(0);
    setTyping(true);
    const timers: ReturnType<typeof setTimeout>[] = [];
    sentences.forEach((_, i) => {
      timers.push(setTimeout(() => setVisible(i + 1), 650 * (i + 1)));
    });
    timers.push(setTimeout(() => setTyping(false), 650 * sentences.length + 350));
    return () => timers.forEach(clearTimeout);
  }, [sentences]);

  return (
    <div>
      <div className="flex items-center gap-3 rounded-2xl bg-slate-50 p-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-white">
          <Sparkles className="h-5 w-5" />
        </span>
        <div>
          <p className="text-sm font-bold text-slate-900">Ассистент страховой</p>
          <p className="text-xs text-slate-500">Объясняю простыми словами · без мелкого шрифта</p>
        </div>
        <Badge tone="blue" className="ml-auto">
          {productName}
        </Badge>
      </div>

      <div className="mt-4 space-y-3">
        {sentences.slice(0, visible).map((s, i) => (
          <div key={i} className="flex gap-3 rounded-2xl border border-slate-100 bg-white p-3.5 shadow-sm">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-xs font-bold text-emerald-800">
              {i + 1}
            </span>
            <p className="text-sm leading-relaxed text-slate-800">{s}</p>
          </div>
        ))}
        {typing && (
          <div className="flex items-center gap-2 px-2 text-xs text-slate-400">
            <span className="flex gap-1">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:120ms]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:240ms]" />
            </span>
            Ассистент печатает…
          </div>
        )}
      </div>

      {!typing && (
        <div className="mt-5 rounded-2xl bg-emerald-50 p-4">
          <p className="flex items-center gap-2 text-sm font-bold text-emerald-900">
            <CheckCircle2 className="h-4 w-4" />
            Итого: {formatMoney(totalCost)} за полис
          </p>
          <p className="mt-1 text-xs text-emerald-800/80">
            {hasInsurance
              ? 'Полис уже добавлен в корзину — нажмите кнопку, чтобы оформить его в один клик.'
              : 'Нажмите кнопку — страхование добавится в корзину и сразу оформится.'}
          </p>
          <Button className="mt-3 w-full" onClick={onBuy} disabled={buying}>
            {buying ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
            {hasInsurance ? 'Оформить полис' : 'Добавить и оформить полис'}
          </Button>
        </div>
      )}
    </div>
  );
}
