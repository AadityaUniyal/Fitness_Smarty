import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError, errorMessage, REQUEST_TIMEOUT_MS, setUnauthorizedHandler, tokenStore } from './api';

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

afterEach(() => {
  vi.unstubAllGlobals();
  setUnauthorizedHandler(null);
});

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

  it('returns nothing for 204 responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    await expect(api.deleteEntry(3)).resolves.toBeUndefined();
  });
});
