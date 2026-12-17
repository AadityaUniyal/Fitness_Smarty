import { API_BASE } from './api';

/** Crash reports: the error message, a short stack and the page path, sent to the server log so the developer
 * hears about crashes. Never the query string or URL fragment (reset links keep their token there), and never
 * tokens or form contents. At most 5 per page load, each message once. */
const MAX_REPORTS = 5;
const sent = new Set<string>();

export type ErrorKind = 'error' | 'unhandledrejection' | 'render';

export function reportError(kind: ErrorKind, error: unknown): void {
  if (import.meta.env.MODE === 'test') return;
  const err = error instanceof Error ? error : new Error(String(error));
  const message = (err.message || 'Unknown error').slice(0, 500);
  if (sent.has(message) || sent.size >= MAX_REPORTS) return;
  sent.add(message);
  const body = {
    kind,
    message,
    stack: (err.stack ?? '').split('\n').slice(0, 15).join('\n').slice(0, 4000),
    path: window.location.pathname.slice(0, 200),
    release: String(import.meta.env.VITE_COMMIT ?? 'dev').slice(0, 40),
  };
  fetch(`${API_BASE}/api/client-errors`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    keepalive: true,
  }).catch(() => undefined);
}

/** Report uncaught errors and rejected promises from anywhere in the app. */
export function installErrorReporting(): void {
  window.addEventListener('error', (e) => reportError('error', e.error ?? e.message));
  window.addEventListener('unhandledrejection', (e) => reportError('unhandledrejection', e.reason));
}
