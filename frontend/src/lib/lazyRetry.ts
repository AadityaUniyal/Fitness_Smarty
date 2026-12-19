import { lazy, type ComponentType } from 'react';

const RELOADED_KEY = 'smarty_chunk_reload';
const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Load a code-split chunk, trying again when the network or CDN fails once.
 *
 * Two failures are common in production: a one-off error from the CDN, and a tab opened before a deploy asking for
 * chunk names that no longer exist. The first is fixed by trying again; the second only by loading the new page, so
 * after the retries fail the page reloads once. The flag in sessionStorage stops a reload loop when the chunk is
 * really gone; the error then reaches the error boundary.
 */
export async function importWithRetry<T>(
  load: () => Promise<T>,
  { retries = 2, delayMs = 600, reload = () => window.location.reload() } = {},
): Promise<T> {
  for (let attempt = 0; ; attempt++) {
    try {
      const mod = await load();
      sessionStorage.removeItem(RELOADED_KEY);
      return mod;
    } catch (e) {
      if (attempt < retries) {
        await wait(delayMs * (attempt + 1));
        continue;
      }
      if (!sessionStorage.getItem(RELOADED_KEY)) {
        sessionStorage.setItem(RELOADED_KEY, '1');
        reload();
        // Keep Suspense showing its fallback while the page reloads.
        return new Promise<T>(() => {});
      }
      throw e;
    }
  }
}

// Same constraint as React's own lazy().
export function lazyRetry<T extends ComponentType<any>>(load: () => Promise<{ default: T }>) {
  return lazy(() => importWithRetry(load));
}
