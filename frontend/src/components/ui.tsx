import { AlertTriangle, Loader2 } from 'lucide-react';
import {
  Children,
  Component,
  cloneElement,
  isValidElement,
  type ButtonHTMLAttributes,
  type ErrorInfo,
  type InputHTMLAttributes,
  type KeyboardEvent,
  type ReactElement,
  type ReactNode,
  type SelectHTMLAttributes,
} from 'react';
import { Link, type LinkProps } from 'react-router-dom';
import { Mascot, type Mood } from './Mascot';

export const cx = (...classes: (string | false | null | undefined)[]) => classes.filter(Boolean).join(' ');

// ── Buttons ────────────────────────────────────────────────────────────────
type Variant = 'primary' | 'secondary' | 'lime' | 'ghost' | 'danger';

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-pink text-ink border-2 border-ink shadow-pop press',
  secondary: 'bg-white text-ink border-2 border-ink shadow-pop press',
  lime: 'bg-lime text-ink border-2 border-ink shadow-pop press',
  danger: 'bg-tomato text-ink border-2 border-ink shadow-pop press',
  ghost: 'text-ink hover:bg-ink/5 border-2 border-transparent',
};

export function buttonClass(variant: Variant = 'primary', size: 'sm' | 'md' | 'lg' = 'md', className?: string) {
  return cx(
    'inline-flex items-center justify-center gap-2 rounded-xl font-bold whitespace-nowrap select-none disabled:cursor-not-allowed disabled:opacity-50',
    size === 'sm' && 'h-9 px-3 text-sm',
    size === 'md' && 'h-11 px-5 text-[15px]',
    size === 'lg' && 'h-14 px-7 text-lg',
    VARIANTS[variant],
    className,
  );
}

/** A link that looks like a button (a <button> inside an <a> is invalid HTML). */
export function ButtonLink({
  variant = 'primary',
  size = 'md',
  className,
  ...rest
}: LinkProps & { variant?: Variant; size?: 'sm' | 'md' | 'lg' }) {
  return <Link viewTransition className={buttonClass(variant, size, className)} {...rest} />;
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled,
  className,
  children,
  type = 'button',
  ...rest
}: ButtonProps) {
  return (
    <button type={type} disabled={disabled || loading} className={buttonClass(variant, size, className)} {...rest}>
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

// ── Layout pieces ──────────────────────────────────────────────────────────
export function PageHeader({
  title,
  subtitle,
  action,
  mood,
}: {
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
  mood?: Mood;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="flex items-end gap-3">
        {mood && <Mascot mood={mood} size={64} className="-mb-1 shrink-0" />}
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">{title}</h1>
          {subtitle && <p className="mt-1 text-[15px] text-ink-soft">{subtitle}</p>}
        </div>
      </div>
      {action}
    </header>
  );
}

type CardTone = 'white' | 'pink' | 'lime' | 'blue' | 'sun' | 'cream';
const CARD_TONES: Record<CardTone, string> = {
  white: 'bg-white',
  pink: 'bg-pink-soft',
  lime: 'bg-lime-soft',
  blue: 'bg-blue-soft',
  sun: 'bg-sun-soft',
  cream: 'bg-cream',
};

export function Card({
  title,
  action,
  children,
  className,
  tone = 'white',
}: {
  title?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  tone?: CardTone;
}) {
  return (
    <section className={cx('rounded-2xl border-2 border-ink p-5 shadow-pop', CARD_TONES[tone], className)}>
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          {title && <h2 className="text-lg font-extrabold tracking-tight">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

// ── Forms ──────────────────────────────────────────────────────────────────
export const inputClass =
  'block rounded-xl border-2 border-ink bg-white px-3 py-2.5 text-[15px] text-ink placeholder:text-ink-soft/60 focus:shadow-pop-sm focus:outline-none disabled:bg-ink/5';

// Full width unless the caller sets a width (two width classes would fight; the stylesheet order picks one).
const widthOr = (className?: string) => (/(^|\s)(w-|flex-1)/.test(className ?? '') ? '' : 'w-full');

export function Field({
  label,
  hint,
  error,
  htmlFor,
  children,
}: {
  label: string;
  hint?: ReactNode;
  error?: string;
  htmlFor?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-bold">
        {label}
      </label>
      {describe(children, htmlFor, error, hint)}
      {error ? (
        <p id={htmlFor && `${htmlFor}-msg`} role="alert" className="text-sm font-semibold text-tomato-deep">
          {error}
        </p>
      ) : (
        hint && (
          <p id={htmlFor && `${htmlFor}-msg`} className="text-sm text-ink-soft">
            {hint}
          </p>
        )
      )}
    </div>
  );
}

/** Point the field's input at its error or hint, and mark it invalid, so screen readers announce both. */
function describe(children: ReactNode, id: string | undefined, error?: string, hint?: ReactNode) {
  if (!id || (!error && !hint) || Children.count(children) !== 1) return children;
  const only = Children.toArray(children)[0];
  if (!isValidElement(only)) return children;
  return cloneElement(only as ReactElement<Record<string, unknown>>, {
    'aria-describedby': `${id}-msg`,
    'aria-invalid': error ? true : undefined,
  });
}

/** Arrow keys move between options of a radio group and select them (WAI-ARIA radio group pattern). */
export function radioGroupKeys(e: KeyboardEvent<HTMLElement>) {
  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (!step) return;
  const radios = [...e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]')];
  const at = radios.indexOf(document.activeElement as HTMLElement);
  if (at === -1) return;
  e.preventDefault();
  const next = radios[(at + step + radios.length) % radios.length];
  next.focus();
  next.click();
}

export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cx(inputClass, widthOr(className), className)} {...rest} />;
}

export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cx(inputClass, 'pr-8', widthOr(className), className)} {...rest}>
      {children}
    </select>
  );
}

/** A row of mutually exclusive choices (a radio group drawn as chunky pills). */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
  size = 'md',
}: {
  label: string;
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (value: T) => void;
  size?: 'sm' | 'md';
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap gap-2" onKeyDown={radioGroupKeys}>
      {options.map((o) => {
        const active = value === o.value;
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(o.value)}
            className={cx(
              'rounded-full border-2 border-ink font-bold transition-transform',
              size === 'sm' ? 'px-3 py-1 text-sm' : 'px-4 py-1.5 text-[15px]',
              active ? 'bg-ink text-paper' : 'bg-white hover:-translate-y-0.5',
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

// ── Feedback ───────────────────────────────────────────────────────────────
export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex flex-col items-center justify-center gap-2 py-12 text-ink-soft">
      <Mascot mood="thinking" size={72} title="" />
      <span className="text-[15px] font-semibold">{label}…</span>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-center gap-4 rounded-2xl border-2 border-ink bg-tomato-soft p-5 shadow-pop">
      <Mascot mood="worried" size={64} animate={false} title="" className="shrink-0" />
      <div>
        <p className="font-extrabold">Couldn't load this</p>
        <p className="mt-1 text-[15px]">{message}</p>
        {onRetry && (
          <Button variant="secondary" size="sm" className="mt-3" onClick={onRetry}>
            Try again
          </Button>
        )}
      </div>
    </div>
  );
}

export function InlineError({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-xl border-2 border-ink bg-tomato-soft px-3 py-2 text-sm font-semibold">
      {message}
    </p>
  );
}

export function Warning({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-2 rounded-xl border-2 border-ink bg-sun-soft px-3 py-2 text-sm">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  );
}

export function EmptyState({
  title,
  body,
  action,
  mood = 'sleepy',
}: {
  title: string;
  body?: ReactNode;
  action?: ReactNode;
  mood?: Mood;
}) {
  return (
    <div className="flex flex-col items-center rounded-2xl border-2 border-dashed border-ink/40 px-4 py-8 text-center">
      <Mascot mood={mood} size={80} title="" />
      <p className="mt-2 text-lg font-extrabold">{title}</p>
      {body && <p className="mx-auto mt-1 max-w-sm text-[15px] text-ink-soft">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

type Tone = 'neutral' | 'lime' | 'pink' | 'blue' | 'sun' | 'tomato';
const TONES: Record<Tone, string> = {
  neutral: 'bg-white',
  lime: 'bg-lime',
  pink: 'bg-pink',
  blue: 'bg-blue text-white',
  sun: 'bg-sun',
  tomato: 'bg-tomato',
};

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1 rounded-full border-2 border-ink px-2 py-0.5 text-xs font-bold whitespace-nowrap',
        TONES[tone],
      )}
    >
      {children}
    </span>
  );
}

/** `overIsBad`: going past max is a warning (calories) rather than a goal met (days logged). */
export function ProgressBar({
  value,
  max,
  label,
  overIsBad = true,
  tone = 'lime',
}: {
  value: number;
  max: number;
  label: string;
  overIsBad?: boolean;
  tone?: 'lime' | 'pink' | 'blue' | 'sun';
}) {
  const share = max > 0 ? Math.min(value / max, 1) : 0;
  const over = overIsBad && value > max;
  const fill = over ? 'bg-tomato' : { lime: 'bg-lime', pink: 'bg-pink', blue: 'bg-blue', sun: 'bg-sun' }[tone];
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={Math.round(max)}
      aria-valuenow={Math.round(value)}
      className="h-3.5 overflow-hidden rounded-full border-2 border-ink bg-white"
    >
      <div
        className={cx('h-full border-r-2 border-ink transition-[width] duration-700', fill, share === 0 && 'border-r-0')}
        style={{ width: `${share * 100}%` }}
      />
    </div>
  );
}

/** Chunky calorie ring. */
export function Ring({
  value,
  max,
  size = 180,
  children,
  label,
}: {
  value: number;
  max: number;
  size?: number;
  children?: ReactNode;
  label: string;
}) {
  const stroke = 18;
  const r = (size - stroke) / 2 - 4;
  const circumference = 2 * Math.PI * r;
  const share = max > 0 ? Math.min(value / max, 1) : 0;
  const over = value > max;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={Math.round(max)}
        aria-valuenow={Math.round(value)}
      >
        <circle cx={size / 2} cy={size / 2} r={r + stroke / 2 + 1} fill="none" stroke="#121212" strokeWidth="2.5" />
        <circle cx={size / 2} cy={size / 2} r={r - stroke / 2 - 1} fill="none" stroke="#121212" strokeWidth="2.5" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#ffffff" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={over ? '#ff4d3d' : '#c6f432'}
          strokeWidth={stroke}
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - share)}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
          style={{ transition: 'stroke-dashoffset 0.9s cubic-bezier(0.22, 1, 0.36, 1)' }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">{children}</div>
    </div>
  );
}

// ── Error boundary ─────────────────────────────────────────────────────────
interface BoundaryState {
  error: Error | null;
}

/** Catches render errors and failed lazy page loads, so one broken screen never blanks the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, BoundaryState> {
  state: BoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): BoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Screen crashed', error, info.componentStack);
  }

  componentDidUpdate(prev: { resetKey?: string }) {
    // Navigating elsewhere gives the next screen a fresh start.
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const chunk = /dynamically imported module|Loading chunk|Importing a module script failed/i.test(error.message);
    return (
      <div role="alert" className="mx-auto flex max-w-md flex-col items-center py-16 text-center">
        <Mascot mood="worried" size={110} title="" />
        <h1 className="mt-4 text-2xl font-extrabold">
          {chunk ? 'This screen didn’t load' : 'Something broke on this screen'}
        </h1>
        <p className="mt-2 text-ink-soft">
          {chunk
            ? navigator.onLine
              ? 'Smarty was probably updated. Reload to get the new version.'
              : 'You’re offline and this screen hasn’t been opened on this device before. Try again when you’re back online.'
            : 'Your data is safe. Reloading usually fixes it.'}
        </p>
        <Button className="mt-6" onClick={() => window.location.reload()}>
          Reload
        </Button>
      </div>
    );
  }
}
