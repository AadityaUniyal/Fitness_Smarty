import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  api,
  ApiError,
  errorMessage,
  needsRecentSignIn,
  RENEW_AFTER_MS,
  renewSessionIfOld,
  REQUEST_TIMEOUT_MS,
  setUnauthorizedHandler,
  tokenIssuedAt,
  tokenStore,
} from './api';

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

afterEach(() => {
  vi.unstubAllGlobals();
  setUnauthorizedHandler(null);
  localStorage.clear();
});

/** A token shaped like the server's (header.payload.signature, base64url), issued `agoMs` before `now`. */
function jwtIssued(agoMs: number, now = Date.now()): string {
  const b64url = (o: unknown) => btoa(JSON.stringify(o)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_');
  const iat = Math.floor((now - agoMs) / 1000);
  return `${b64url({ alg: 'HS256', typ: 'JWT' })}.${b64url({ sub: '7', iat, sid: 'abc?>~' })}.signature`;
}

describe('api client', () => {
  it('turns FastAPI validation errors into readable sentences', async () => {
    const res = json(422, {
      detail: [{ loc: ['body', 'password'], msg: 'String should have at least 8 characters', type: 'string_too_short' }],
    });
    expect(await errorMessage(res)).toBe('Password: string should have at least 8 characters');
  });

  it('passes plain error details through', async () => {
    expect(await errorMessage(json(409, { detail: 'Email already registered' }))).toBe('Email already registered');
  });

  it('sends the bearer token and parses JSON', async () => {
    tokenStore.set('abc');
    const fetchMock = vi.fn().mockResolvedValue(json(200, { id: 1, name: 'Asha' }));
    vi.stubGlobal('fetch', fetchMock);
    const me = await api.me();
    expect(me).toMatchObject({ name: 'Asha' });
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe('Bearer abc');
  });

  it('signs out when a signed-in request is rejected', async () => {
    tokenStore.set('expired');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(401, { detail: 'Not authenticated' })));
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    await expect(api.me()).rejects.toBeInstanceOf(ApiError);
    expect(handler).toHaveBeenCalledOnce();
  });

  it('explains when the server cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(api.me()).rejects.toMatchObject({ status: 0, message: expect.stringMatching(/Can't reach/) });
  });

  it('gives up on a request that never answers, with a retryable error', async () => {
    vi.useFakeTimers();
    try {
      vi.stubGlobal(
        'fetch',
        vi.fn(
          (_url: string, init: RequestInit) =>
            new Promise((_resolve, reject) =>
              init.signal!.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError'))),
            ),
        ),
      );
      const pending = expect(api.parseMeal('2 roti')).rejects.toMatchObject({ status: 408 });
      await vi.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS);
      await pending;
    } finally {
      vi.useRealTimers();
    }
  });

  it('keeps the server’s reason code, so the app can ask for a fresh sign-in', async () => {
    tokenStore.set('abc');
    const detail = { code: 'reauth_required', message: 'For your safety, sign in again to do this.' };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(403, { detail })));
    const error = await api.signOutEverywhere().catch((e: unknown) => e);
    expect(error).toMatchObject({ status: 403, code: 'reauth_required', message: detail.message });
    expect(needsRecentSignIn(error)).toBe(true);
    expect(needsRecentSignIn(new ApiError(403, 'Your current password is wrong'))).toBe(false);
  });

  it('ignores a late 401 for a token this device has since replaced', async () => {
    tokenStore.set('old');
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        tokenStore.set('new'); // e.g. signed out and someone signed in while the request was in flight
        return json(401, { detail: 'You were signed out, please sign in again' });
      }),
    );
    await expect(api.me()).rejects.toMatchObject({ status: 401 });
    expect(handler).not.toHaveBeenCalled();
    expect(tokenStore.get()).toBe('new');
  });

  it('signs out on the server with the token, in a request that outlives the page', async () => {
    tokenStore.set('abc');
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetchMock);
    await api.logout();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/auth\/logout$/);
    expect(init).toMatchObject({ method: 'POST', keepalive: true });
    expect(init.headers.Authorization).toBe('Bearer abc');
  });

  it('returns nothing for 204 responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    await expect(api.deleteEntry(3)).resolves.toBeUndefined();
  });
});

describe('session renewal', () => {
  it('reads when a token was issued, and nothing from a token it cannot read', () => {
    const now = Date.UTC(2026, 11, 18, 12);
    expect(tokenIssuedAt(jwtIssued(60_000, now))).toBe(now - 60_000);
    expect(tokenIssuedAt('not-a-jwt')).toBeNull();
    expect(tokenIssuedAt('a.%%%.c')).toBeNull();
  });

  it('renews a token older than 12 hours and keeps the new one', async () => {
    tokenStore.set(jwtIssued(RENEW_AFTER_MS + 60_000));
    const fetchMock = vi.fn().mockResolvedValue(json(200, { access_token: 'renewed', token_type: 'bearer' }));
    vi.stubGlobal('fetch', fetchMock);
    await renewSessionIfOld();
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/auth\/renew$/);
    expect(tokenStore.get()).toBe('renewed');
  });

  it('leaves a young or unreadable token alone', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const young = jwtIssued(RENEW_AFTER_MS - 60_000);
    tokenStore.set(young);
    await renewSessionIfOld();
    tokenStore.set('opaque-token');
    await renewSessionIfOld();
    tokenStore.clear();
    await renewSessionIfOld();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('keeps the current token when renewal fails, and never stores one for a session that has ended', async () => {
    const old = jwtIssued(RENEW_AFTER_MS + 60_000);
    tokenStore.set(old);
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(renewSessionIfOld()).resolves.toBeUndefined();
    expect(tokenStore.get()).toBe(old);

    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        tokenStore.clear(); // signed out while the renewal was in flight
        return json(200, { access_token: 'renewed', token_type: 'bearer' });
      }),
    );
    await renewSessionIfOld();
    expect(tokenStore.get()).toBeNull();
  });

  it('asks once when two triggers fire together', async () => {
    tokenStore.set(jwtIssued(RENEW_AFTER_MS + 60_000));
    const fetchMock = vi.fn().mockResolvedValue(json(200, { access_token: 'renewed', token_type: 'bearer' }));
    vi.stubGlobal('fetch', fetchMock);
    await Promise.all([renewSessionIfOld(), renewSessionIfOld()]);
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});
