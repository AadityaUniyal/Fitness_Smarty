import { describe, expect, it, vi } from 'vitest';
import { ApiError } from './api';
import { memoryStore, Outbox, type OutboxStore } from './outbox';
import type { LogIn } from './types';

const meal: LogIn = { eaten_on: '2026-12-14', meal: 'lunch', items: [{ food_code: 'T1', grams: 80 }] };
const offline = () => Promise.reject(new ApiError(0, 'offline'));
const noTimers = () => 0 as unknown as ReturnType<typeof setTimeout>;

function setup(send: (body: LogIn) => Promise<unknown>, store: OutboxStore = memoryStore()) {
  const box = new Outbox(store, send, noTimers);
  box.setUser(1);
  return { box, store };
}

describe('outbox', () => {
  it('sends straight away when online and keeps nothing', async () => {
    const send = vi.fn().mockResolvedValue([]);
    const { box } = setup(send);
    await expect(box.submit(meal, 'Lunch')).resolves.toBe('synced');
    expect(send).toHaveBeenCalledWith(expect.objectContaining({ client_id: expect.any(String), meal: 'lunch' }));
    expect(await box.pending()).toEqual([]);
  });

  it('queues offline and sends later with the same idempotency key', async () => {
    const send = vi.fn().mockImplementationOnce(offline).mockResolvedValue([]);
    const { box } = setup(send);
    await expect(box.submit(meal, 'Lunch')).resolves.toBe('queued');
    expect(await box.pending()).toHaveLength(1);

    const synced = vi.fn();
    box.on('synced', synced);
    await box.flush();
    expect(await box.pending()).toEqual([]);
    expect(synced).toHaveBeenCalledOnce();
    expect(send.mock.calls[1][0].client_id).toBe(send.mock.calls[0][0].client_id);
  });

  it('discards only the current user\'s queued meals when their account is deleted', async () => {
    const store = memoryStore();
    const { box } = setup(offline, store);
    await box.submit(meal, 'Lunch');
    box.setUser(2);
    await box.submit(meal, 'Dinner');
    box.setUser(1);
    await box.discardAll();
    expect(await box.pending()).toEqual([]);
    expect((await store.all()).map((m) => m.user_id)).toEqual([2]);
  });

  it('rejects input the server refuses instead of retrying it forever', async () => {
    const send = vi.fn().mockRejectedValue(new ApiError(422, 'Grams: must be positive'));
    const { box } = setup(send);
    await expect(box.submit(meal, 'Lunch')).rejects.toThrow('Grams');
    expect(await box.pending()).toEqual([]);
  });

  it('keeps meals for retry on server errors and rate limits', async () => {
    const send = vi.fn().mockRejectedValueOnce(new ApiError(503, 'down')).mockRejectedValueOnce(new ApiError(429, 'slow'));
    const { box } = setup(send);
    await expect(box.submit(meal, 'Lunch')).resolves.toBe('queued');
    await box.flush();
    expect(await box.pending()).toHaveLength(1);
  });

  it('only sends meals logged by the signed-in user', async () => {
    const store = memoryStore();
    const send = vi.fn().mockImplementationOnce(offline).mockResolvedValue([]);
    const { box } = setup(send, store);
    await box.submit(meal, 'Lunch'); // queued for user 1

    box.setUser(2);
    await box.flush();
    expect(send).toHaveBeenCalledTimes(1);
    expect(await store.all()).toHaveLength(1);

    box.setUser(1);
    await box.flush();
    expect(send).toHaveBeenCalledTimes(2);
    expect(await store.all()).toHaveLength(0);
  });

  it('shares one run between concurrent flushes, so nothing is sent twice', async () => {
    const store = memoryStore();
    await store.put({ client_id: 'a', user_id: 1, body: meal, label: 'Lunch', created_at: 1 });
    const send = vi.fn().mockResolvedValue([]);
    const box = new Outbox(store, send, noTimers);
    box.setUser(1);
    await Promise.all([box.flush(), box.flush(), box.flush()]);
    expect(send).toHaveBeenCalledTimes(1);
  });

  it('reports meals the server drops during a background flush', async () => {
    const store = memoryStore();
    await store.put({ client_id: 'b', user_id: 1, body: meal, label: 'Dinner', created_at: 1 });
    const box = new Outbox(store, vi.fn().mockRejectedValue(new ApiError(400, 'Unknown food code')), noTimers);
    const dropped = vi.fn();
    box.on('dropped', dropped);
    box.setUser(1);
    await box.flush();
    expect(dropped).toHaveBeenCalledWith(expect.objectContaining({ label: 'Dinner' }), 'Unknown food code');
    expect(await store.all()).toEqual([]);
  });

  it('keeps every queued meal when the login has expired', async () => {
    const store = memoryStore();
    await store.put({ client_id: 'c', user_id: 1, body: meal, label: 'Lunch', created_at: 1 });
    await store.put({ client_id: 'd', user_id: 1, body: meal, label: 'Dinner', created_at: 2 });
    const send = vi.fn().mockRejectedValue(new ApiError(401, 'Not authenticated'));
    const box = new Outbox(store, send, noTimers);
    const dropped = vi.fn();
    box.on('dropped', dropped);
    box.setUser(1);
    await box.flush();
    expect(dropped).not.toHaveBeenCalled();
    expect(await store.all()).toHaveLength(2);
    await expect(box.submit(meal, 'Snacks')).resolves.toBe('queued');
  });

  it('stops a running flush when someone else signs in', async () => {
    const store = memoryStore();
    await store.put({ client_id: 'e', user_id: 1, body: meal, label: 'Lunch', created_at: 1 });
    await store.put({ client_id: 'f', user_id: 1, body: meal, label: 'Dinner', created_at: 2 });
    let box: Outbox;
    const send = vi.fn().mockImplementation(async () => {
      box.setUser(2); // user 2 signs in while the first meal is on its way
      return [];
    });
    box = new Outbox(store, send, noTimers);
    box.setUser(1);
    await box.flush();
    expect(send).toHaveBeenCalledTimes(1);
    expect((await store.all()).map((m) => m.client_id)).toEqual(['f']);
  });
});
