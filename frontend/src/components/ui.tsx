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
  useEffect,
  useId,
  useRef,
} from 'react';
import { createPortal } from 'react-dom';
import { Link, type LinkProps } from 'react-router-dom';
import { reportError } from '@/lib/report';

export const cx = (...classes: (string | false | null | undefined)[]) => classes.filter(Boolean).join(' ');

// ── Buttons ────────────────────────────────────────────────────────────────
type Variant = 'primary' | 'secondary' | 'lime' | 'ghost' | 'danger';

const VARIANTS: Record<Variant, string> = {
  primary: 'shine bg-lime text-night press hover:shadow-glow',
  secondary: 'bg-raised text-fg border border-line press hover:border-fg/25',
  lime: 'shine bg-lime text-night press hover:shadow-glow',
  danger: 'bg-tomato text-night press',
  ghost: 'text-fg hover:bg-fg/8 border border-transparent',
};

export function buttonClass(variant: Variant = 'primary', size: 'sm' | 'md' | 'lg' = 'md', className?: string) {
  return cx(
    'inline-flex items-center justify-center gap-2 rounded-full font-bold tracking-wide whitespace-nowrap select-none disabled:cursor-not-allowed disabled:opacity-40',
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
  eyebrow,
}: {
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
  eyebrow?: string;
}) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <p className="mb-2 text-xs font-bold tracking-[0.2em] text-lime uppercase">{eyebrow}</p>}
        <h1 className="font-display text-5xl sm:text-6xl">{title}</h1>
        {subtitle && <p className="mt-3 max-w-2xl text-[15px] text-muted">{subtitle}</p>}
      </div>
      {action}
    </header>
  );
}

type CardTone = 'white' | 'pink' | 'lime' | 'blue' | 'sun' | 'cream';
const CARD_TONES: Record<CardTone, string> = {
  white: 'card-sheen bg-surface',
  pink: 'tone-pink bg-pink-soft',
  lime: 'tone-lime bg-lime-soft',
  blue: 'tone-blue bg-blue-soft',
  sun: 'tone-sun bg-sun-soft',
  cream: 'card-sheen bg-raised',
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
    <section className={cx('rounded-3xl border border-line p-5 shadow-lift sm:p-6', CARD_TONES[tone], className)}>
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          {title && <h2 className="text-sm font-bold tracking-[0.14em] text-muted uppercase">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

// ── Forms ──────────────────────────────────────────────────────────────────
export const inputClass =
  'block rounded-xl border border-line bg-raised px-3.5 py-2.5 text-[15px] text-fg placeholder:text-muted/70 transition-colors focus:border-lime/70 focus:outline-none disabled:opacity-50';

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
          <p id={htmlFor && `${htmlFor}-msg`} className="text-sm text-muted">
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
              'rounded-full border font-bold transition-colors',
              size === 'sm' ? 'px-3 py-1 text-sm' : 'px-4 py-1.5 text-[15px]',
              active ? 'border-lime bg-lime text-night' : 'border-line bg-raised text-fg hover:border-fg/30',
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
    <div role="status" className="flex flex-col items-center justify-center gap-2 py-12 text-muted">
      <span className="relative size-10" aria-hidden>
        <span className="absolute inset-0 rounded-full border-2 border-line" />
        <span className="absolute inset-0 animate-spin rounded-full border-2 border-transparent border-t-lime" />
      </span>
      <span className="text-sm font-semibold tracking-wide">{label}…</span>
    </div>
  );
}

/** A page-shaped placeholder while a page's data loads: a title and a few cards with a light sweeping across. */
export function PageSkeleton({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="space-y-6" aria-busy="true">
      <span className="sr-only">{label}…</span>
      <div aria-hidden className="space-y-3">
        <div className="skeleton h-3 w-32 rounded-full" />
        <div className="skeleton h-12 w-2/3 max-w-md rounded-2xl" />
        <div className="skeleton h-4 w-1/2 max-w-sm rounded-full" />
      </div>
      <div aria-hidden className="skeleton h-40 rounded-3xl" />
      <div aria-hidden className="grid gap-6 md:grid-cols-[3fr_2fr]">
        <div className="skeleton h-64 rounded-3xl" />
        <div className="skeleton h-64 rounded-3xl" />
      </div>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-center gap-4 rounded-2xl border border-line bg-tomato-soft p-5 shadow-lift">
      <AlertTriangle className="size-6 shrink-0 text-tomato" aria-hidden />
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
    <p role="alert" className="rounded-xl border border-line bg-tomato-soft px-3 py-2 text-sm font-semibold">
      {message}
    </p>
  );
}

export function Warning({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-2 rounded-xl border border-line bg-sun-soft px-3 py-2 text-sm">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  );
}

export function EmptyState({ title, body, action }: { title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center rounded-3xl border border-dashed border-fg/15 px-4 py-10 text-center">
      <p className="mt-2 text-lg font-extrabold">{title}</p>
      {body && <p className="mx-auto mt-1 max-w-sm text-[15px] text-muted">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

type Tone = 'neutral' | 'lime' | 'pink' | 'blue' | 'sun' | 'tomato';
const TONES: Record<Tone, string> = {
  neutral: 'bg-surface',
  lime: 'bg-lime text-night',
  pink: 'bg-pink text-night',
  blue: 'bg-blue text-white',
  sun: 'bg-sun text-night',
  tomato: 'bg-tomato text-night',
};

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5 text-xs font-bold whitespace-nowrap',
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
  const fill = over
    ? 'bg-tomato text-night'
    : { lime: 'bg-lime text-night', pink: 'bg-pink text-night', blue: 'bg-blue', sun: 'bg-sun text-night' }[tone];
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={Math.round(max)}
      aria-valuenow={Math.round(value)}
      className="h-2 overflow-hidden rounded-full bg-fg/10"
    >
      <div
        className={cx('bar-fill h-full rounded-full transition-[width] duration-700', fill)}
        style={{ width: `${share * 100}%` }}
      />
    </div>
  );
}

// ── Dialog ─────────────────────────────────────────────────────────────────
const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * A modal dialog over the page (WAI-ARIA dialog pattern). When it opens, focus moves to the control marked
 * `data-autofocus`, or else the first one; Tab stays inside; Escape calls onClose; on close, focus goes back to
 * where it was. `alert` makes it an alertdialog: one that interrupts to ask about something with consequences,
 * such as losing data.
 */
export function Dialog({
  title,
  description,
  children,
  onClose,
  alert = false,
}: {
  title: string;
  /** Read out with the title when the dialog opens. */
  description?: ReactNode;
  children: ReactNode;
  onClose: () => void;
  alert?: boolean;
}) {
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const root = panel.current;
    const first =
      root?.querySelector<HTMLElement>('[data-autofocus]:not([disabled])') ??
      root?.querySelector<HTMLElement>(FOCUSABLE);
    (first ?? root)?.focus();
    return () => {
      if (before?.isConnected) before.focus();
    };
  }, []);

  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      const root = panel.current;
      if (!root) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      } else if (e.key === 'Tab') {
        const items = [...root.querySelectorAll<HTMLElement>(FOCUSABLE)];
        const at = document.activeElement;
        if (!items.length) {
          e.preventDefault();
          root.focus();
        } else if (!root.contains(at) || at === (e.shiftKey ? items[0] : items[items.length - 1])) {
          e.preventDefault();
          (e.shiftKey ? items[items.length - 1] : items[0]).focus();
        }
      }
    }
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  return createPortal(
    // A click on the backdrop keeps focus inside instead of dropping it on the page underneath.
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-night/70 p-4 backdrop-blur-sm sm:items-center"
      onMouseDown={(e) => e.target === e.currentTarget && e.preventDefault()}
    >
      <div
        ref={panel}
        role={alert ? 'alertdialog' : 'dialog'}
        aria-modal="true"
        aria-labelledby={`${id}-title`}
        aria-describedby={description ? `${id}-desc` : undefined}
        tabIndex={-1}
        className="animate-pop-in w-full max-w-md rounded-3xl border border-line bg-surface p-5 shadow-lift focus:outline-none sm:p-6"
      >
        <h2 id={`${id}-title`} className="text-xl font-extrabold">
          {title}
        </h2>
        {description && (
          <div id={`${id}-desc`} className="mt-2 text-[15px] leading-relaxed">
            {description}
          </div>
        )}
        {children}
      </div>
    </div>,
    document.body,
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
    reportError('render', error);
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
        <AlertTriangle className="size-12 text-tomato" aria-hidden />
        <h1 className="mt-4 text-2xl font-extrabold">
          {chunk ? 'This screen didn’t load' : 'Something broke on this screen'}
        </h1>
        <p className="mt-2 text-muted">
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
