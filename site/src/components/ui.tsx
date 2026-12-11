import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

// Shared class helper intentionally lives beside the UI primitives.
// eslint-disable-next-line react-refresh/only-export-components
export function cn(...parts: Array<string | false | null | undefined>) {
  return parts.filter(Boolean).join(' ');
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline';
  size?: 'sm' | 'md' | 'lg';
};

export function Button({ variant = 'primary', size = 'md', className, ...props }: ButtonProps) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-2xl font-bold transition-all active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#6595FE]/60';
  const variants: Record<string, string> = {
    primary: 'bg-[#FE8B2C] text-[#112353] shadow-[0_8px_20px_rgba(254,139,44,0.22)] hover:bg-[#F47D20] hover:shadow-[0_10px_24px_rgba(254,139,44,0.28)]',
    secondary: 'border border-[#D7E2FD] bg-[#E9EEFE] text-[#284E9C] hover:border-[#B9CCFB] hover:bg-[#D7E2FD]',
    ghost: 'text-slate-600 hover:bg-[#E9EEFE] hover:text-[#112353]',
    danger: 'border border-red-200 bg-red-50 text-red-700 hover:bg-red-100',
    outline: 'border border-slate-200 bg-white text-[#112353] hover:border-[#B9CCFB] hover:bg-[#F7F9FF]',
  };
  const sizes: Record<string, string> = {
    sm: 'h-9 px-4 text-sm',
    md: 'h-11 px-5 text-sm',
    lg: 'h-12 px-6 text-base',
  };
  return <button className={cn(base, variants[variant], sizes[size], className)} {...props} />;
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className={cn('rounded-[28px] border border-slate-100 bg-white shadow-[0_10px_32px_rgba(17,35,83,0.06)]', className)}>
      {children}
    </div>
  );
}

export function Badge({
  children,
  tone = 'slate',
  className,
}: {
  children: ReactNode;
  tone?: 'slate' | 'emerald' | 'red' | 'amber' | 'blue' | 'success';
  className?: string;
}) {
  const tones: Record<string, string> = {
    slate: 'bg-slate-100 text-slate-700',
    emerald: 'bg-[#FFEAD8] text-[#9D5217]',
    red: 'bg-red-100 text-red-700',
    amber: 'bg-[#FFF0DE] text-[#9D5217]',
    blue: 'bg-[#E9EEFE] text-[#284E9C]',
    success: 'bg-[#E5F6EC] text-[#247A45]',
  };
  return (
    <span className={cn('inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold', tones[tone], className)}>
      {children}
    </span>
  );
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        'h-12 w-full rounded-2xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-900 placeholder:font-medium placeholder:text-slate-400 outline-none transition-shadow focus:border-[#6595FE] focus:ring-4 focus:ring-[#6595FE]/15',
        className,
      )}
      {...props}
    />
  );
}

export function Checkbox({
  checked,
  onChange,
  label,
  hint,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  hint?: string;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 select-none">
      <button
        type="button"
        role="checkbox"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={cn(
          'mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md border-2 transition-colors',
          checked ? 'border-[#3860BA] bg-[#3860BA] text-white' : 'border-slate-300 bg-white text-transparent',
        )}
      >
        <svg viewBox="0 0 12 12" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.5">
          <path d="M2 6.5 4.5 9 10 3" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      <span>
        <span className="block text-sm font-bold text-slate-900">{label}</span>
        {hint && <span className="mt-0.5 block text-xs leading-relaxed text-slate-500">{hint}</span>}
      </span>
    </label>
  );
}

export function Dialog({
  open,
  onClose,
  title,
  children,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  wide?: boolean;
}) {
  if (!open) return null;

  // A portal escapes page stacking contexts (e.g. the footer) and overflow clipping.
  return createPortal(
    <div className="fixed inset-0 z-[100] flex items-end justify-center p-0 sm:items-center sm:p-6" role="dialog" aria-modal="true">
      <button aria-label="Закрыть" onClick={onClose} className="absolute inset-0 bg-[#112353]/55 backdrop-blur-sm" />
      <div
        className={cn(
          'relative max-h-[92vh] w-full overflow-y-auto rounded-t-[30px] bg-white shadow-2xl sm:rounded-[30px]',
          wide ? 'sm:max-w-2xl' : 'sm:max-w-lg',
        )}
      >
        <div className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-slate-100 bg-white/95 px-6 py-4 backdrop-blur">
          <h3 className="text-base font-extrabold text-slate-900">{title}</h3>
          <button
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-full text-slate-500 transition-colors hover:bg-[#E9EEFE] hover:text-[#112353]"
            aria-label="Закрыть диалог"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="px-6 py-5">{children}</div>
      </div>
    </div>,
    document.body,
  );
}

export function EmptyState({
  title,
  text,
  action,
  image,
  imageAlt = '',
  eyebrow,
}: {
  title: string;
  text: string;
  action?: ReactNode;
  image?: string;
  imageAlt?: string;
  eyebrow?: string;
}) {
  return (
    <Card className="overflow-hidden border-[#E1E7F5] bg-white/90 px-6 py-8 sm:px-10 sm:py-9">
      <div className={cn('grid items-center gap-5', image ? 'sm:grid-cols-[1fr_210px]' : '')}>
        <div className="text-center sm:text-left">
          {eyebrow && (
            <span className="mb-2 inline-flex items-center rounded-full bg-[#E9EEFE] px-3 py-1 text-[11px] font-extrabold uppercase tracking-[0.12em] text-[#3860BA]">
              {eyebrow}
            </span>
          )}
          <h2 className="text-xl font-extrabold tracking-tight text-slate-900 sm:text-2xl">{title}</h2>
          <p className="mx-auto mt-2 max-w-lg text-sm leading-relaxed text-slate-500 sm:mx-0">{text}</p>
          {action && <div className="mt-5 flex justify-center sm:justify-start">{action}</div>}
        </div>
        {image && (
          <img
            src={image}
            alt={imageAlt}
            className="mx-auto max-h-48 w-40 object-contain drop-shadow-[0_12px_18px_rgba(17,35,83,0.08)] sm:max-h-44 sm:w-48"
            loading="lazy"
          />
        )}
      </div>
    </Card>
  );
}
