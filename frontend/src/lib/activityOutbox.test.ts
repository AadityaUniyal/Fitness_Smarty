import { beforeEach, describe, expect, it, vi } from 'vitest';
import { discardActivity, flushActivityOutbox, pendingActivity, submitCardio } from './activityOutbox';
import { ApiError } from './api';

const mocks = vi.hoisted(() => ({ addCardio: vi.fn(), saveActivityDay: vi.fn() }));

vi.mock('./api', async (importOriginal) => {
  const real = await importOriginal<typeof import('./api')>();
  return { ...real, api: { ...real.api, addCardio: mocks.addCardio, saveActivityDay: mocks.saveActivityDay } };
});

const UNREACHABLE = new ApiError(0, 'Can’t reach the server.');
const WALK = { day: '2026-12-19', kind: 'walk', minutes: 25 } as const;

describe('activity outbox', () => {
  beforeEach(() => {
    localStorage.removeItem('smarty_activity_outbox_v1');
    mocks.addCardio.mockReset();
    mocks.saveActivityDay.mockReset();
  });

  it('counts and discards per account', async () => {
    mocks.addCardio.mockRejectedValue(UNREACHABLE);
    await submitCardio(7, WALK);
    await submitCardio(7, WALK);
    await submitCardio(8, WALK);
    expect(pendingActivity(7)).toBe(2);

    discardActivity(7);
    expect(pendingActivity(7)).toBe(0);
    expect(pendingActivity(8)).toBe(1);
  });

  it('keeps a save made while a flush is still sending', async () => {
    mocks.addCardio.mockRejectedValueOnce(UNREACHABLE);
    await submitCardio(7, WALK);

    let answer!: () => void;
    mocks.addCardio.mockImplementationOnce(() => new Promise<void>((resolve) => (answer = resolve)));
    const flushing = flushActivityOutbox(7);
    mocks.addCardio.mockRejectedValueOnce(UNREACHABLE);
    expect(await submitCardio(7, { ...WALK, minutes: 40 })).toBe('queued');
    answer();

    expect(await flushing).toBe(1);
    expect(pendingActivity(7)).toBe(1);
  });

  it('drops a save the server refuses for good, keeps one it could not reach', async () => {
    mocks.addCardio.mockRejectedValue(UNREACHABLE);
    await submitCardio(7, WALK);
    await submitCardio(7, WALK);
    mocks.addCardio.mockRejectedValueOnce(new ApiError(422, 'Bad minutes')).mockRejectedValueOnce(UNREACHABLE);

    expect(await flushActivityOutbox(7)).toBe(0);
    expect(pendingActivity(7)).toBe(1);
  });
});
