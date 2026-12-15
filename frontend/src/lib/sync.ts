import { useEffect, useState } from 'react';
import { connection } from './api';
import { outbox, type PendingMeal } from './outbox';

/** False when the browser says it is offline or the last request could not reach the server. */
export function useOnline(): boolean {
  const browserOnline = () => (typeof navigator === 'undefined' ? true : navigator.onLine);
  const [online, setOnline] = useState(() => browserOnline() && connection.online);
  useEffect(() => {
    const update = () => setOnline(browserOnline() && connection.online);
    const goOnline = () => {
      connection.markOnline();
      update();
    };
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', update);
    const unsubscribe = connection.subscribe(update);
    return () => {
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', update);
      unsubscribe();
    };
  }, []);
  return online;
}

export function usePendingMeals(): PendingMeal[] {
  const [pending, setPending] = useState<PendingMeal[]>([]);
  useEffect(() => {
    void outbox.pending().then(setPending);
    return outbox.on('change', setPending);
  }, []);
  return pending;
}

/** Re-run `reload` whenever queued meals reach the server. */
export function useReloadOnSync(reload: () => void) {
  useEffect(() => outbox.on('synced', reload), [reload]);
}
