import { describe, expect, it, vi } from 'vitest';
import { ApiError } from './api';
import { memoryStore } from './outbox';
import { SetsQueue, type PendingSets, type SetsSave } from './setsQueue';

const noTimers = () => 0 as unknown as ReturnType<typeof setTimeout>;
const offline = () => Promise.reject(new ApiError(0, 'offline'));
const save = (reps: number, recorded_at: string): SetsSave => ({
  performed_on: '2026-12-17',
  exercise_key: 'push_up',
  sets: [{ weight_kg: null, reps, rir: 2 }],
  recorded_at,
});

function setup(send: (b: SetsSave) => Promise<unknown>) {
  const store = memoryStore<PendingSets>();
  const queue = new SetsQueue(store, send, noTimers);
  queue.setUser(1);
  return { queue, store };
}

describe('sets queue', () => {
  it('keeps a save made offline and sends it later with its own day and time', async () => {
    const send = vi.fn().mockImplementationOnce(offline).mockResolvedValue({ saved: 1 });
    const { queue } = setup(send);
    await expect(queue.submit(save(10, '2026-12-17T23:50:00Z'))).resolves.toBe('queued');
    expect(await queue.pending()).toHaveLength(1);
    await queue.flush();
    expect(await queue.pending()).toEqual([]);
    expect(send).toHaveBeenLastCalledWith(save(10, '2026-12-17T23:50:00Z'));
  });

  it('keeps only the newest waiting save of one exercise', async () => {
    const send = vi.fn().mockImplementation(offline);
    const { queue } = setup(send);
    await queue.submit(save(8, '2026-12-17T10:00:00Z'));
    await queue.submit(save(12, '2026-12-17T10:05:00Z'));
    const pending = await queue.pending();
    expect(pending).toHaveLength(1);
    expect(pending[0].body.sets[0].reps).toBe(12);
  });

  it('drops a save the server already has a newer version of', async () => {
    const { queue } = setup(() => Promise.reject(new ApiError(409, 'newer save stored')));
    await expect(queue.submit(save(8, '2026-12-17T10:00:00Z'))).resolves.toBe('superseded');
    expect(await queue.pending()).toEqual([]);
  });

  it('rejects sets the server refuses and keeps nothing', async () => {
    const { queue } = setup(() => Promise.reject(new ApiError(422, 'needs a weight')));
    await expect(queue.submit(save(8, '2026-12-17T10:00:00Z'))).rejects.toThrow('needs a weight');
    expect(await queue.pending()).toEqual([]);
  });

  it('does not remove a newer save queued while an older one was in flight', async () => {
    let release!: () => void;
    const send = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (release = () => resolve({ saved: 1 }))))
      .mockImplementation(offline);
    const { queue } = setup(send);
    const first = queue.submit(save(8, '2026-12-17T10:00:00Z'));
    await queue.submit(save(12, '2026-12-17T10:05:00Z'));
    release();
    await first;
    const pending = await queue.pending();
    expect(pending.map((p) => p.body.sets[0].reps)).toEqual([12]);
  });
});
