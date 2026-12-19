import { beforeEach, describe, expect, it, vi } from 'vitest';
import { importWithRetry } from './lazyRetry';

describe('importWithRetry', () => {
  beforeEach(() => sessionStorage.clear());

  it('returns the module when a later attempt succeeds', async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error('500')).mockResolvedValueOnce({ default: 'ok' });
    const reload = vi.fn();
    await expect(importWithRetry(load, { delayMs: 0, reload })).resolves.toEqual({ default: 'ok' });
    expect(load).toHaveBeenCalledTimes(2);
    expect(reload).not.toHaveBeenCalled();
  });

  it('reloads the page once when every attempt fails', async () => {
    const load = vi.fn().mockRejectedValue(new Error('gone'));
    const reload = vi.fn();
    void importWithRetry(load, { retries: 1, delayMs: 0, reload });
    await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1));
    expect(load).toHaveBeenCalledTimes(2);
  });

  it('throws instead of reloading again after a reload already happened', async () => {
    sessionStorage.setItem('smarty_chunk_reload', '1');
    const load = vi.fn().mockRejectedValue(new Error('gone'));
    const reload = vi.fn();
    await expect(importWithRetry(load, { retries: 1, delayMs: 0, reload })).rejects.toThrow('gone');
    expect(reload).not.toHaveBeenCalled();
  });
});
