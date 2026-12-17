import { act, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, SLOW_AFTER_MS, tokenStore } from '@/lib/api';
import { WakeBanner } from './WakeBanner';

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  tokenStore.clear();
});

describe('WakeBanner', () => {
  it('appears only while a request waits longer than a few seconds, then goes away', async () => {
    vi.useFakeTimers();
    let answer!: (r: Response) => void;
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((resolve) => (answer = resolve))));
    tokenStore.set('abc');
    render(<WakeBanner />);
    const pending = api.me();

    await act(async () => vi.advanceTimersByTime(SLOW_AFTER_MS - 100));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    await act(async () => vi.advanceTimersByTime(200));
    expect(screen.getByRole('status')).toHaveTextContent('Waking up the server');

    await act(async () => {
      answer(new Response(JSON.stringify({ id: 1 }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
      await pending;
    });
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
