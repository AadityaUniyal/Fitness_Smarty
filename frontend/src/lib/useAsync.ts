import { useCallback, useEffect, useRef, useState } from 'react';
import { messageOf } from './api';

interface AsyncState<T> {
  data: T | undefined;
  error: string | undefined;
  loading: boolean;
}

/**
 * Load data on mount and when `deps` change.
 * - When `deps` change (another day, another range) the old data is dropped, so it is never shown under the new title.
 * - `reload` refetches the same thing and keeps the old data on screen meanwhile; if that fails, `error` is set
 *   alongside the old `data`, and callers should say the refresh failed.
 */
export function useAsync<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const [state, setState] = useState<AsyncState<T>>({ data: undefined, error: undefined, loading: true });
  const [version, setVersion] = useState(0);
  const lastVersion = useRef(version);

  useEffect(() => {
    let current = true;
    const isReload = lastVersion.current !== version;
    lastVersion.current = version;
    setState((s) => ({ data: isReload ? s.data : undefined, error: undefined, loading: true }));
    load().then(
      (data) => current && setState({ data, error: undefined, loading: false }),
      (error) => current && setState((s) => ({ ...s, error: messageOf(error), loading: false })),
    );
    return () => {
      current = false;
    };
    // `load` is recreated every render; callers list what it depends on in `deps`.
  }, [...deps, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { ...state, reload };
}

/** Call `onNewDay` when the page comes back into view on a later calendar day than `shownDate`. */
export function useDayRollover(shownDate: string | undefined, today: () => string, onNewDay: () => void) {
  useEffect(() => {
    if (!shownDate) return;
    const check = () => {
      if (document.visibilityState === 'visible' && today() !== shownDate) onNewDay();
    };
    document.addEventListener('visibilitychange', check);
    window.addEventListener('focus', check);
    const timer = setInterval(check, 60_000);
    return () => {
      document.removeEventListener('visibilitychange', check);
      window.removeEventListener('focus', check);
      clearInterval(timer);
    };
  }, [shownDate, today, onNewDay]);
}
