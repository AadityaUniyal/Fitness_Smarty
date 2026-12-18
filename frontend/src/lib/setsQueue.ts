// Offline-first workout saves.
//
// Each finished exercise is written to a durable queue on the device first, then sent. There is one queued save
// per person, day and exercise: a newer save of the same exercise replaces an older one still waiting. Every save
// carries the day it belongs to and the moment it was recorded, so a save that goes out after midnight still
// lands on the workout's day, and the server can refuse a save older than the one it has (409), whatever order
// saves from two phones arrive in. Rules: docs/RUNBOOK.md, "Offline saves and two devices".
import { api, ApiError } from './api';
import { indexedDbStore, isRetryable, memoryStore, needsSignIn, type OutboxStore } from './outbox';
import type { WorkoutSetIn } from './types';

export interface SetsSave {
  performed_on: string;
  exercise_key: string;
  sets: WorkoutSetIn[];
  recorded_at: string;
}

export interface PendingSets {
  client_id: string;
  user_id: number;
  body: SetsSave;
}

/** synced: the server has it. queued: kept on this device for later. superseded: a newer save was already there. */
export type SetsResult = 'synced' | 'queued' | 'superseded';

const keyOf = (userId: number, b: Pick<SetsSave, 'performed_on' | 'exercise_key'>) =>
  `${userId}|${b.performed_on}|${b.exercise_key}`;

export class SetsQueue {
  private userId: number | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private listeners = new Set<(pending: PendingSets[]) => void>();

  constructor(
    private store: OutboxStore<PendingSets>,
    private send: (b: SetsSave) => Promise<unknown> = (b) =>
      api.saveSets(b.exercise_key, b.sets, b.performed_on, b.recorded_at),
    private schedule: (fn: () => void, ms: number) => ReturnType<typeof setTimeout> = (fn, ms) => setTimeout(fn, ms),
  ) {}

  onChange(fn: (pending: PendingSets[]) => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  setUser(userId: number | null) {
    this.userId = userId;
    void this.emit();
    if (userId !== null) void this.flush();
  }

  async pending(): Promise<PendingSets[]> {
    if (this.userId === null) return [];
    return (await this.store.all()).filter((p) => p.user_id === this.userId);
  }

  /** Store the save, then try to send it. Rejects (keeping nothing) when the server refuses the sets themselves. */
  async submit(body: SetsSave): Promise<SetsResult> {
    if (this.userId === null) throw new Error('Sign in before saving a workout.');
    const item = { client_id: keyOf(this.userId, body), user_id: this.userId, body };
    await this.store.put(item);
    await this.emit();
    return this.deliver(item, true);
  }

  async flush(): Promise<void> {
    const owner = this.userId;
    for (const item of await this.pending()) {
      if (this.userId !== owner) break;
      if ((await this.deliver(item, false)) === 'queued') break; // offline: the rest would fail the same way
    }
  }

  /** Throw away this person's queued saves (their account is gone). */
  async discardAll(): Promise<void> {
    for (const p of await this.pending()) await this.store.remove(p.client_id);
    await this.emit();
  }

  private async deliver(item: PendingSets, rethrow: boolean): Promise<SetsResult> {
    try {
      await this.send(item.body);
      await this.removeIfSame(item);
      return 'synced';
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        await this.removeIfSame(item);
        return 'superseded';
      }
      if (needsSignIn(e) || isRetryable(e)) {
        this.retryLater();
        return 'queued';
      }
      await this.removeIfSame(item);
      if (rethrow) throw e;
      return 'superseded';
    }
  }

  /** A newer save of the same exercise may have been queued while this one was in flight: keep that one. */
  private async removeIfSame(item: PendingSets) {
    const now = (await this.store.all()).find((p) => p.client_id === item.client_id);
    if (now && now.body.recorded_at === item.body.recorded_at) await this.store.remove(item.client_id);
    await this.emit();
  }

  private retryLater() {
    if (this.timer) return;
    this.timer = this.schedule(() => {
      this.timer = null;
      void this.flush();
    }, 30_000);
  }

  private async emit() {
    const pending = await this.pending();
    this.listeners.forEach((fn) => fn(pending));
  }
}

const canUseIndexedDb = typeof indexedDB !== 'undefined';
export const setsQueue = new SetsQueue(
  canUseIndexedDb ? indexedDbStore<PendingSets>('smarty-sets', 'sets') : memoryStore<PendingSets>(),
);

if (typeof window !== 'undefined') {
  window.addEventListener('online', () => void setsQueue.flush());
}
