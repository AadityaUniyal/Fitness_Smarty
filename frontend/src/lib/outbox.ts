// Offline-first meal logging.
//
// Every meal is written to a durable queue on the device first, then sent. Each queued meal carries a
// client-generated id, and the server stores a (user, client_id) pair at most once, so retrying after a
// timeout or a dropped connection can never log the same meal twice. That is what makes it safe to retry
// blindly: on start-up, when the browser comes back online, and on a backoff timer.
import { api, ApiError } from './api';
import type { LogIn, Nutrients } from './types';

export interface PendingMeal {
  client_id: string;
  user_id: number;
  body: LogIn;
  label: string;
  created_at: number;
  /** What the meal adds up to, so screens can count it before it reaches the server. */
  totals?: Nutrients;
}

/** Where queued writes live. IndexedDB in the browser; an in-memory map in tests. */
export interface OutboxStore<T extends { client_id: string } = PendingMeal> {
  all(): Promise<T[]>;
  put(item: T): Promise<void>;
  remove(clientId: string): Promise<void>;
}

export function memoryStore<T extends { client_id: string } = PendingMeal>(): OutboxStore<T> {
  const items = new Map<string, T>();
  return {
    all: async () => [...items.values()],
    put: async (meal) => void items.set(meal.client_id, meal),
    remove: async (id) => void items.delete(id),
  };
}

export function indexedDbStore<T extends { client_id: string } = PendingMeal>(
  name = 'smarty',
  storeName = 'outbox',
): OutboxStore<T> {
  let db: Promise<IDBDatabase> | null = null;
  const open = () =>
    (db ??= new Promise((resolve, reject) => {
      const req = indexedDB.open(name, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(storeName, { keyPath: 'client_id' });
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    }));
  const run = <T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>) =>
    open().then(
      (database) =>
        new Promise<T>((resolve, reject) => {
          const req = fn(database.transaction(storeName, mode).objectStore(storeName));
          req.onsuccess = () => resolve(req.result);
          req.onerror = () => reject(req.error);
        }),
    );
  return {
    all: () => run<T[]>('readonly', (s) => s.getAll() as IDBRequest<T[]>),
    put: (meal) => run('readwrite', (s) => s.put(meal)).then(() => undefined),
    remove: (id) => run('readwrite', (s) => s.delete(id)).then(() => undefined),
  };
}

export function newClientId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  // RFC 4122 v4 from Math.random: fine for idempotency keys, which only need to be unique per user.
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
}

/** 0 = network unreachable; 408/429/5xx = the server may succeed later. */
export const isRetryable = (e: unknown) =>
  e instanceof ApiError && (e.status === 0 || e.status === 408 || e.status === 429 || e.status >= 500);

/** 401: the login expired. The meal is fine; keep it until this person signs in again. */
export const needsSignIn = (e: unknown) => e instanceof ApiError && e.status === 401;

export type SubmitResult = 'synced' | 'queued';

interface OutboxEvents {
  /** Pending count for the current user changed. */
  change: (pending: PendingMeal[]) => void;
  /** At least one queued meal reached the server: views showing logged food should reload. */
  synced: () => void;
  /** A queued meal was rejected for good and removed from the queue. */
  dropped: (meal: PendingMeal, reason: string) => void;
}

type Handlers = { [K in keyof OutboxEvents]: Set<OutboxEvents[K]> };

export class Outbox {
  private userId: number | null = null;
  private inFlight = new Set<string>();
  private flushing: Promise<void> | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private failures = 0;
  private handlers: Handlers = { change: new Set(), synced: new Set(), dropped: new Set() };

  constructor(
    private store: OutboxStore,
    private send: (body: LogIn) => Promise<unknown> = api.addToLog,
    // Wrapped: browsers throw "Illegal invocation" if setTimeout is called as a method of another object.
    private schedule: (fn: () => void, ms: number) => ReturnType<typeof setTimeout> = (fn, ms) => setTimeout(fn, ms),
  ) {}

  on<K extends keyof OutboxEvents>(event: K, handler: OutboxEvents[K]): () => void {
    (this.handlers[event] as Set<OutboxEvents[K]>).add(handler);
    return () => (this.handlers[event] as Set<OutboxEvents[K]>).delete(handler);
  }

  /** Meals are only ever sent with the token of the user who logged them. */
  setUser(userId: number | null) {
    this.userId = userId;
    void this.emitChange();
    if (userId !== null) void this.flush();
  }

  async pending(): Promise<PendingMeal[]> {
    if (this.userId === null) return [];
    const mine = (await this.store.all()).filter((m) => m.user_id === this.userId);
    return mine.sort((a, b) => a.created_at - b.created_at);
  }

  /**
   * Save a meal. Resolves 'synced' when the server has it, 'queued' when it is stored on the device and will be
   * sent later. Rejects (and keeps nothing) when the server refuses it, so the user can fix the input.
   */
  async submit(body: LogIn, label: string, totals?: Nutrients): Promise<SubmitResult> {
    if (this.userId === null) throw new Error('Sign in before logging food.');
    const meal: PendingMeal = {
      client_id: newClientId(),
      user_id: this.userId,
      body,
      label,
      created_at: Date.now(),
      totals,
    };
    await this.store.put(meal);
    await this.emitChange();
    try {
      if (await this.deliver(meal)) {
        this.emit('synced');
        return 'synced';
      }
      // A flush was already sending this meal: wait for it, then report what really happened.
      await this.flushing;
      const still = (await this.store.all()).some((m) => m.client_id === meal.client_id);
      return still ? 'queued' : 'synced';
    } catch (e) {
      if (needsSignIn(e)) return 'queued';
      if (isRetryable(e)) {
        this.scheduleRetry();
        return 'queued';
      }
      await this.store.remove(meal.client_id);
      await this.emitChange();
      throw e;
    }
  }

  /**
   * Throw away everything queued for the current user: their account is gone. Server ids can be reused, so a meal
   * left behind could otherwise be sent into the next account that gets the same id on this device.
   */
  async discardAll(): Promise<void> {
    for (const m of await this.pending()) await this.store.remove(m.client_id);
    await this.emitChange();
  }

  /** "Retry now" from the sync banner: skip the backoff wait. */
  retryNow(): Promise<void> {
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.retryTimer = null;
    return this.flush();
  }

  /** Send everything queued for the current user, oldest first. Concurrent calls share one run. */
  flush(): Promise<void> {
    this.flushing ??= this.flushOnce().finally(() => {
      this.flushing = null;
    });
    return this.flushing;
  }

  private async flushOnce() {
    let synced = false;
    const owner = this.userId;
    for (const meal of await this.pending()) {
      // Someone signed out or another person signed in mid-run: stop, so no meal goes out with their token.
      if (this.userId !== owner || meal.user_id !== owner) break;
      try {
        if (await this.deliver(meal)) synced = true;
      } catch (e) {
        if (needsSignIn(e)) break;
        if (isRetryable(e)) {
          this.scheduleRetry();
          break; // Offline or server trouble: the rest would fail the same way.
        }
        await this.store.remove(meal.client_id);
        this.emit('dropped', meal, e instanceof Error ? e.message : 'Rejected by the server');
      }
    }
    if (synced) {
      this.failures = 0;
      this.emit('synced');
    }
    await this.emitChange();
  }

  /** Returns false if another call is already sending this meal (the server would dedupe it anyway). */
  private async deliver(meal: PendingMeal): Promise<boolean> {
    if (this.inFlight.has(meal.client_id)) return false;
    this.inFlight.add(meal.client_id);
    try {
      await this.send({ ...meal.body, client_id: meal.client_id });
      await this.store.remove(meal.client_id);
      await this.emitChange();
      return true;
    } finally {
      this.inFlight.delete(meal.client_id);
    }
  }

  /** Exponential backoff with full jitter: 2 s, 4 s, 8 s ... capped at 5 minutes. */
  private scheduleRetry() {
    if (this.retryTimer) return;
    const cap = Math.min(300_000, 2_000 * 2 ** this.failures);
    this.failures += 1;
    this.retryTimer = this.schedule(() => {
      this.retryTimer = null;
      void this.flush();
    }, Math.random() * cap);
  }

  private async emitChange() {
    const pending = await this.pending();
    this.handlers.change.forEach((h) => h(pending));
  }

  private emit(event: 'synced'): void;
  private emit(event: 'dropped', meal: PendingMeal, reason: string): void;
  private emit(event: 'synced' | 'dropped', meal?: PendingMeal, reason?: string) {
    if (event === 'synced') this.handlers.synced.forEach((h) => h());
    else this.handlers.dropped.forEach((h) => h(meal!, reason!));
  }
}

const canUseIndexedDb = typeof indexedDB !== 'undefined';
export const outbox = new Outbox(canUseIndexedDb ? indexedDbStore() : memoryStore());

if (typeof window !== 'undefined') {
  window.addEventListener('online', () => void outbox.flush());
}
