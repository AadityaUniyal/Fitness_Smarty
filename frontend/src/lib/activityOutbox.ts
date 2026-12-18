// Offline-first queue for daily activity metrics and cardio sessions, mirroring outbox.ts.
import { api, ApiError } from './api';
import { newClientId, type SubmitResult } from './outbox';
import type { CardioSessionIn, DailyMetricIn } from './types';

type ActivityOp =
  | { id: string; user_id: number; kind: 'day'; body: DailyMetricIn }
  | { id: string; user_id: number; kind: 'cardio'; body: CardioSessionIn };

const STORAGE_KEY = 'smarty_activity_outbox_v1';

const isRetryable = (e: unknown) =>
  e instanceof ApiError && (e.status === 0 || e.status === 408 || e.status === 429 || e.status >= 500);

function readQueue(): ActivityOp[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as ActivityOp[]) : [];
  } catch {
    return [];
  }
}

function writeQueue(items: ActivityOp[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch {
    // Storage full or unavailable; best-effort.
  }
}

async function sendOp(op: ActivityOp): Promise<void> {
  if (op.kind === 'day') {
    await api.saveActivityDay(op.body);
  } else {
    await api.addCardio(op.body);
  }
}

export async function submitActivityDay(userId: number, body: DailyMetricIn): Promise<SubmitResult> {
  const op: ActivityOp = { id: newClientId(), user_id: userId, kind: 'day', body };
  const queue = [
    ...readQueue().filter((q) => !(q.user_id === userId && q.kind === 'day' && q.body.day === body.day)),
    op,
  ];
  writeQueue(queue);
  try {
    await sendOp(op);
    writeQueue(readQueue().filter((q) => q.id !== op.id));
    return 'synced';
  } catch (e) {
    if (isRetryable(e) || (e instanceof ApiError && e.status === 401)) return 'queued';
    writeQueue(readQueue().filter((q) => q.id !== op.id));
    throw e;
  }
}

export async function submitCardio(userId: number, body: Omit<CardioSessionIn, 'client_id'>): Promise<SubmitResult> {
  const withId: CardioSessionIn = { ...body, client_id: newClientId() };
  const op: ActivityOp = { id: withId.client_id!, user_id: userId, kind: 'cardio', body: withId };
  writeQueue([...readQueue(), op]);
  try {
    await sendOp(op);
    writeQueue(readQueue().filter((q) => q.id !== op.id));
    return 'synced';
  } catch (e) {
    if (isRetryable(e) || (e instanceof ApiError && e.status === 401)) return 'queued';
    writeQueue(readQueue().filter((q) => q.id !== op.id));
    throw e;
  }
}

export async function flushActivityOutbox(userId: number): Promise<number> {
  let flushed = 0;
  // Ids that are finished with: sent, or refused for good. Only those leave the queue, re-read at the end, so a
  // save made while this runs (or by another flush) is never overwritten.
  const done = new Set<string>();
  for (const op of readQueue().filter((q) => q.user_id === userId)) {
    try {
      await sendOp(op);
      flushed += 1;
      done.add(op.id);
    } catch (e) {
      if (!(isRetryable(e) || (e instanceof ApiError && e.status === 401))) done.add(op.id);
    }
  }
  if (done.size) writeQueue(readQueue().filter((q) => !done.has(q.id)));
  return flushed;
}

/** How many activity days and cardio sessions this account still has waiting on this device. */
export function pendingActivity(userId: number): number {
  return readQueue().filter((q) => q.user_id === userId).length;
}

/** Drops this account's queued activity; other accounts' saves on this device stay. */
export function discardActivity(userId: number): void {
  writeQueue(readQueue().filter((q) => q.user_id !== userId));
}
