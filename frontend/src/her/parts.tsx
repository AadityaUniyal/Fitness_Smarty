// Sakhi's own building blocks. They share nothing visual with components/ui.tsx: no ink outlines, no hard shadows.
import { Loader2 } from 'lucide-react';
import type { ReactNode } from 'react';
import { cx } from '@/components/ui';
import { Chandni, type ChandniMood } from './Chandni';

export function SoftCard({
  children,
  className,
  tone = 'white',
}: {
  children: ReactNode;
  className?: string;
  tone?: 'white' | 'faint' | 'petal' | 'sage' | 'marigold';
}) {
  const tones = {
    white: 'bg-white/85',
    faint: 'bg-white/55',
    petal: 'bg-petal',
    sage: 'bg-sage-soft',
    marigold: 'bg-marigold-soft',
  };
  return <section className={cx('rounded-[1.75rem] p-6 shadow-soft', tones[tone], className)}>{children}</section>;
}

export function SakhiTitle({ title, subtitle, mood }: { title: string; subtitle?: ReactNode; mood?: ChandniMood }) {
  return (
    <header className="mb-8 flex items-center gap-4">
      {mood && <Chandni mood={mood} size={72} className="shrink-0" />}
      <div>
        <h1 className="sakhi-display text-4xl font-semibold sm:text-5xl">{title}</h1>
        {subtitle && <p className="mt-2 max-w-2xl text-[15px] leading-relaxed text-plum-soft">{subtitle}</p>}
      </div>
    </header>
  );
}

export function SakhiLoading({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-16 text-plum-soft">
      <Loader2 className="size-5 animate-spin" aria-hidden />
      {label}
    </div>
  );
}

export function SakhiError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <SoftCard tone="marigold" className="text-center">
      <Chandni mood="thinking" size={64} className="mx-auto" />
      <p className="mt-3 font-medium">{message}</p>
      {onRetry && (
        <button type="button" className={pillClass('primary', 'mt-4')} onClick={onRetry}>
          Try again
        </button>
      )}
    </SoftCard>
  );
}

export function pillClass(variant: 'primary' | 'quiet' = 'primary', className?: string) {
  return cx(
    'inline-flex items-center justify-center gap-2 rounded-full px-5 py-2.5 text-[15px] font-semibold transition-colors',
    variant === 'primary' ? 'bg-rose text-white hover:bg-rose-deep' : 'bg-white/70 text-plum hover:bg-white',
    className,
  );
}
