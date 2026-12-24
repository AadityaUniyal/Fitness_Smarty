import { Eye, EyeOff } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { setDiscreet, useDiscreet } from '@/lib/discreet';
import { cx } from './ui';

/** The on/off switch for discreet mode (kept on this device only). */
export function DiscreetToggle({ className }: { className?: string }) {
  const on = useDiscreet();
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      onClick={() => setDiscreet(!on)}
      className={cx(
        'press inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-bold transition-colors',
        on ? 'border-moon bg-moon text-night' : 'border-line bg-raised text-muted hover:text-fg',
        className,
      )}
    >
      {on ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
      Discreet mode
    </button>
  );
}

/**
 * In discreet mode, keeps its content blurred and hidden from screen readers until tapped; the reveal lasts until
 * the page is left. Outside discreet mode it renders the content as is.
 */
export function Reveal({
  children,
  label = 'Show',
  tappable = true,
}: {
  children: ReactNode;
  label?: string;
  /** False inside a link: shows a plain label instead of a button (the link leads to a page that can reveal). */
  tappable?: boolean;
}) {
  const discreet = useDiscreet();
  const [shown, setShown] = useState(false);
  if (!discreet || shown) return <>{children}</>;
  return (
    <div className="relative">
      <div aria-hidden className="pointer-events-none blur-lg select-none">
        {children}
      </div>
      <div className="absolute inset-0 flex items-center justify-center">
        {tappable ? (
          <button
            type="button"
            onClick={() => setShown(true)}
            className="press inline-flex items-center gap-2 rounded-full border border-line bg-raised px-4 py-2 text-sm font-bold"
          >
            <Eye className="size-4" aria-hidden /> {label}
          </button>
        ) : (
          <span className="inline-flex items-center gap-2 rounded-full border border-line bg-raised px-4 py-2 text-sm font-bold">
            <EyeOff className="size-4" aria-hidden /> {label}
          </span>
        )}
      </div>
    </div>
  );
}
