import { useEffect, useRef, useState, type CSSProperties, type ElementType, type ReactNode } from 'react';

export const prefersReducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/** Mark the document as able to animate (so content is never hidden when JS fails or motion is reduced). */
export function enableMotion() {
  if (typeof IntersectionObserver !== 'undefined' && !prefersReducedMotion()) {
    document.documentElement.classList.add('motion-ready');
  }
}

/** True once the element has scrolled into view (and stays true). */
export function useInView<T extends Element>(options: IntersectionObserverInit = { threshold: 0.08 }) {
  const ref = useRef<T | null>(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (typeof IntersectionObserver === 'undefined') {
      setInView(true);
      return;
    }
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setInView(true);
        observer.disconnect();
      }
    }, options);
    observer.observe(el);
    return () => observer.disconnect();
    // Observer options are fixed per element, so the effect runs once.
  }, []);
  return { ref, inView };
}

interface RevealProps {
  children: ReactNode;
  as?: ElementType;
  variant?: 'up' | 'scale' | 'left' | 'right';
  delay?: number;
  className?: string;
  style?: CSSProperties;
}

/** Fades and slides its content in the first time it scrolls into view. */
export function Reveal({ children, as: Tag = 'div', variant = 'up', delay = 0, className, style }: RevealProps) {
  const { ref, inView } = useInView<HTMLElement>({ threshold: 0.05, rootMargin: '0px 0px -40px 0px' });
  return (
    <Tag
      ref={ref}
      data-reveal={variant}
      className={`reveal ${inView ? 'is-visible' : ''} ${className ?? ''}`}
      style={{ transitionDelay: `${delay}ms`, ...style }}
    >
      {children}
    </Tag>
  );
}

/** Counts up to `value` once visible. */
export function CountUp({
  value,
  decimals = 0,
  duration = 1200,
  suffix = '',
}: {
  value: number;
  decimals?: number;
  duration?: number;
  suffix?: string;
}) {
  const { ref, inView } = useInView<HTMLSpanElement>({ threshold: 0.6 });
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (!inView) return;
    if (prefersReducedMotion()) {
      setShown(value);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min((now - start) / duration, 1);
      setShown(value * (1 - Math.pow(1 - t, 3)));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [inView, value, duration]);
  const format = (n: number) =>
    n.toLocaleString('en-IN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix;
  // Screen readers (and anything else reading the text) get the final value, never a number mid-animation.
  return (
    <span ref={ref} className="tabular-nums">
      <span aria-hidden="true">{format(shown)}</span>
      <span className="sr-only">{format(value)}</span>
    </span>
  );
}

/** Types `text` out character by character, then calls onDone. Restarts when `text` changes. */
export function useTypewriter(text: string, active: boolean, speed = 45) {
  const [typed, setTyped] = useState('');
  useEffect(() => {
    if (!active) return;
    if (prefersReducedMotion()) {
      setTyped(text);
      return;
    }
    setTyped('');
    let i = 0;
    const timer = setInterval(() => {
      i += 1;
      setTyped(text.slice(0, i));
      if (i >= text.length) clearInterval(timer);
    }, speed);
    return () => clearInterval(timer);
  }, [text, active, speed]);
  return typed;
}

/**
 * How far an element has travelled through the viewport: 0 when its top reaches the bottom of the screen, 1 when its
 * bottom leaves the top. Without a ref, the whole page's scroll. Stays at 1 when motion is reduced.
 */
export function useScrollProgress<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [progress, setProgress] = useState(prefersReducedMotion() ? 1 : 0);
  useEffect(() => {
    if (prefersReducedMotion()) return;
    let frame = 0;
    const measure = () => {
      frame = 0;
      const el = ref.current;
      if (el) {
        const rect = el.getBoundingClientRect();
        const travel = rect.height + window.innerHeight;
        setProgress(Math.min(1, Math.max(0, (window.innerHeight - rect.top) / travel)));
      } else {
        const max = document.documentElement.scrollHeight - window.innerHeight;
        setProgress(max > 0 ? Math.min(1, window.scrollY / max) : 0);
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);
  return { ref, progress };
}

/** For a tall section with a sticky child: 0 when the section's top reaches the top of the screen (it pins), 1
 * when its bottom reaches the bottom (it unpins). */
export function usePinnedProgress<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [progress, setProgress] = useState(0);
  useEffect(() => {
    let frame = 0;
    const measure = () => {
      frame = 0;
      const el = ref.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const travel = rect.height - window.innerHeight;
      setProgress(travel > 0 ? Math.min(1, Math.max(0, -rect.top / travel)) : 0);
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);
  return { ref, progress };
}
