// Sakhi's building blocks, in Smarty's dark style: hairline borders, raised surfaces and a moon-violet accent.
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
    white: 'card-sheen bg-surface',
    faint: 'bg-surface/60',
    petal: 'tone-moon bg-moon-soft',
    sage: 'bg-sage-soft',
    marigold: 'tone-sun bg-marigold-soft',
  };
  return (
    <section className={cx('rounded-3xl border border-line p-5 shadow-lift sm:p-6', tones[tone], className)}>
      {children}
    </section>
  );
}

export function SakhiTitle({ title, subtitle, mood }: { title: string; subtitle?: ReactNode; mood?: ChandniMood }) {
  return (
    <header className="mb-8 flex items-center gap-4">
      {mood && <Chandni mood={mood} size={72} className="shrink-0" />}
      <div>
        <p className="mb-2 text-xs font-bold tracking-[0.2em] text-moon uppercase">Sakhi</p>
        <h1 className="font-display text-5xl sm:text-6xl">{title}</h1>
        {subtitle && <p className="mt-3 max-w-2xl text-[15px] leading-relaxed text-muted">{subtitle}</p>}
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
    'press inline-flex h-11 items-center justify-center gap-2 rounded-full px-5 text-[15px] font-bold tracking-wide disabled:cursor-not-allowed disabled:opacity-40',
    variant === 'primary'
      ? 'shine bg-moon text-night hover:shadow-[0_10px_40px_-10px_rgb(182_156_255/0.55)]'
      : 'border border-line bg-raised text-fg hover:border-fg/25',
    className,
  );
}
