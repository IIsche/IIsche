import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Loader2, Send, ShieldCheck, Sparkles } from 'lucide-react';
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
  onToggle: (value: boolean) => void;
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
          ? 'rounded-[22px] border-2 border-[#6595FE] bg-[#E9EEFE]/70 p-4'
          : 'rounded-[22px] border border-[#D7E2FD] bg-gradient-to-br from-[#F5F7FF] to-white p-4'
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-2xl bg-[#E9EEFE]">
            <img src="/images/fox-thinking.png" alt="" className="h-10 w-10 object-contain" loading="lazy" />
          </span>
          <div>
            <p className="text-sm font-extrabold text-slate-900">Защитить покупку</p>
            <p className="text-xs font-medium text-slate-500">12 месяцев · от {formatMoney(unitCost)}</p>
          </div>
        </div>
        <Badge tone="blue"><Sparkles className="h-3 w-3" /> AI-советник</Badge>
      </div>

      <div className="mt-4 rounded-2xl bg-white/80 p-3.5">
        <Checkbox
          checked={hasInsurance}
          onChange={onToggle}
          label={`Добавить страхование — ${formatMoney(totalCost)}`}
          hint="Падение, жидкость, механические повреждения и кража из дома"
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

      <Dialog open={askOpen} onClose={() => setAskOpen(false)} title="Понятно о защите покупки">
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
    // Reset the typewriter animation when the product changes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setVisible(0);
    setTyping(true);
    const timers: ReturnType<typeof setTimeout>[] = [];
    sentences.forEach((_, index) => {
      timers.push(setTimeout(() => setVisible(index + 1), 650 * (index + 1)));
    });
    timers.push(setTimeout(() => setTyping(false), 650 * sentences.length + 350));
    return () => timers.forEach(clearTimeout);
  }, [sentences]);

  return (
    <div>
      <div className="flex items-center gap-3 rounded-[22px] bg-[#E9EEFE] p-3.5">
        <span className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-2xl bg-white">
          <img src="/images/fox-thinking.png" alt="Лисёнок-ассистент думает над условиями" className="h-14 w-14 object-contain" />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-extrabold text-slate-900">Ассистент ЛисПолиса</p>
          <p className="mt-0.5 text-xs font-semibold text-slate-500">Три коротких ответа — без мелкого шрифта</p>
        </div>
        <Badge tone="blue" className="ml-auto max-w-[150px] truncate">{productName}</Badge>
      </div>

      <div className="mt-4 space-y-3">
        {sentences.slice(0, visible).map((sentence, index) => (
          <div key={index} className="flex gap-3 rounded-2xl border border-slate-100 bg-white p-3.5 shadow-[0_4px_14px_rgba(17,35,83,0.04)]">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#3860BA] text-xs font-extrabold text-white">
              {index + 1}
            </span>
            <p className="text-sm font-medium leading-relaxed text-slate-700">{sentence}</p>
          </div>
        ))}
        {typing && (
          <div className="flex items-center gap-2 px-2 text-xs font-semibold text-slate-400">
            <span className="flex gap-1">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#6595FE]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#6595FE] [animation-delay:120ms]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#6595FE] [animation-delay:240ms]" />
            </span>
            Ассистент готовит ответ…
          </div>
        )}
      </div>

      {!typing && (
        <div className="mt-5 rounded-[22px] border border-[#D7E2FD] bg-[#F5F7FF] p-4">
          <p className="flex items-center gap-2 text-sm font-extrabold text-[#284E9C]">
            <CheckCircle2 className="h-4 w-4" />
            Итого: {formatMoney(totalCost)} за полис
          </p>
          <p className="mt-1 text-xs font-medium leading-relaxed text-slate-600">
            {hasInsurance
              ? 'Полис уже добавлен в корзину — нажмите кнопку, чтобы оформить его.'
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
