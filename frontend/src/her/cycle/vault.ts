// Sakhi's cycle vault: what is stored, and opening, saving and re-keying it.
//
// Everything here runs in the browser. The server receives only the output of crypto.ts, so the period dates
// below never leave the device unencrypted.
import { api as defaultApi, ApiError, tokenStore } from '@/lib/api';
import type { HerVault, HerVaultIn } from '@/lib/types';
import {
  aadFor,
  decryptJson,
  deriveKey,
  encryptJson,
  fromBase64,
  KDF_ITERATIONS,
  randomBytes,
  toBase64,
  VAULT_SCHEME,
} from './crypto';

export interface Period {
  start: string; // first day of bleeding, YYYY-MM-DD
  end: string | null; // last day, if logged
}

export const FLOWS = ['spotting', 'light', 'medium', 'heavy'] as const;
export type Flow = (typeof FLOWS)[number];

export const SYMPTOMS = {
  cramps: 'Cramps',
  headache: 'Headache',
  bloating: 'Bloating',
  tender: 'Tender breasts',
  back: 'Back ache',
  acne: 'Breakouts',
  low_mood: 'Low mood',
  poor_sleep: 'Poor sleep',
  hot_flush: 'Hot flushes',
  night_sweats: 'Night sweats',
} as const;
export type Symptom = keyof typeof SYMPTOMS;
/** Offered in the check-in around menopause (or on a day that already has them). */
export const MENOPAUSE_SYMPTOMS: readonly Symptom[] = ['hot_flush', 'night_sweats'];

/** One day's check-in. Every field is optional: log as much or as little as you like. */
export interface DayLog {
  energy?: 1 | 2 | 3 | 4 | 5; // 1 drained ... 5 great
  flow?: Flow;
  symptoms?: Symptom[];
}

export interface VaultSettings {
  /** On hormonal contraception: bleeds are withdrawal bleeds, so predictions and patterns are paused. */
  hormonal?: boolean;
}

export interface VaultData {
  v: 2;
  periods: Period[]; // sorted by start, no overlaps
  days: Record<string, DayLog>; // by date, YYYY-MM-DD
  settings: VaultSettings;
}

export interface VaultSession {
  userId: number;
  token: string | null; // the sign-in this session belongs to
  key: CryptoKey;
  salt: string;
  iterations: number;
  version: number;
  updatedAt: string;
  data: VaultData;
}

export type VaultApi = Pick<typeof defaultApi, 'herVault' | 'saveHerVault'>;

export class VaultInputError extends Error {}

export class VaultMovedError extends Error {
  constructor() {
    super('Your passphrase was changed on another device. Unlock again with the new one.');
    this.name = 'VaultMovedError';
  }
}

export const MIN_PASSPHRASE_LENGTH = 10;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export function emptyVault(): VaultData {
  return { v: 2, periods: [], days: {}, settings: {} };
}

/**
 * Check what came out of decryption: it was written by this code, but maybe an older or newer version of it.
 * Version 1 (periods only) is read and upgraded; version 2 added day logs and settings. The version moved so that
 * an older copy of Sakhi refuses a v2 vault instead of saving over it without the day logs.
 */
export function parseVaultData(value: unknown): VaultData {
  const data = value as { v?: unknown; periods?: unknown; days?: unknown; settings?: unknown } | null;
  if (!data || (data.v !== 1 && data.v !== 2) || !Array.isArray(data.periods)) {
    throw new Error('This vault was saved by a different version of Sakhi. Reload the page and try again.');
  }
  const periods = (data.periods as Partial<Period>[])
    .filter((p): p is Period => !!p && typeof p.start === 'string' && DATE.test(p.start))
    .map((p) => ({ start: p.start, end: typeof p.end === 'string' && DATE.test(p.end) ? p.end : null }));
  const days: Record<string, DayLog> = {};
  if (data.v === 2 && data.days && typeof data.days === 'object') {
    for (const [day, raw] of Object.entries(data.days as Record<string, unknown>)) {
      const log = cleanDayLog(raw);
      if (DATE.test(day) && log) days[day] = log;
    }
  }
  const settings = data.v === 2 && data.settings && typeof data.settings === 'object' ? data.settings : {};
  return {
    v: 2,
    periods: sortPeriods(periods),
    days,
    settings: { hormonal: (settings as VaultSettings).hormonal === true || undefined },
  };
}

/** Keep only well-formed fields; null when nothing is left. */
export function cleanDayLog(raw: unknown): DayLog | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Record<string, unknown>;
  const log: DayLog = {};
  if (typeof r.energy === 'number' && Number.isInteger(r.energy) && r.energy >= 1 && r.energy <= 5) {
    log.energy = r.energy as DayLog['energy'];
  }
  if (typeof r.flow === 'string' && (FLOWS as readonly string[]).includes(r.flow)) log.flow = r.flow as Flow;
  if (Array.isArray(r.symptoms)) {
    const known = [...new Set(r.symptoms.filter((x): x is Symptom => typeof x === 'string' && x in SYMPTOMS))];
    if (known.length) log.symptoms = known.sort();
  }
  return Object.keys(log).length ? log : null;
}

function sortPeriods(periods: Period[]): Period[] {
  return [...periods].sort((a, b) => a.start.localeCompare(b.start));
}

// ── Edits: pure functions, so a save that lost a race can be re-applied to the newer copy ─────────────
export type VaultEdit = (data: VaultData) => VaultData;

export function addPeriod(start: string, end: string | null, today: string): VaultEdit {
  return (data) => {
    if (!DATE.test(start)) throw new VaultInputError('Pick the day your period started.');
    if (start > today) throw new VaultInputError("A period can't start in the future.");
    if (end !== null && end < start) throw new VaultInputError('The last day comes before the first day.');
    if (end !== null && end > today) throw new VaultInputError("The last day can't be in the future.");
    for (const p of data.periods) {
      if (p.start === start) throw new VaultInputError('A period starting that day is already logged.');
      const pEnd = p.end ?? p.start;
      const thisEnd = end ?? start;
      if (start <= pEnd && p.start <= thisEnd) {
        throw new VaultInputError(`That overlaps the period logged from ${p.start}.`);
      }
    }
    return { ...data, periods: sortPeriods([...data.periods, { start, end }]) };
  };
}

export function setPeriodEnd(start: string, end: string | null, today: string): VaultEdit {
  return (data) => {
    const rest = data.periods.filter((p) => p.start !== start);
    if (rest.length === data.periods.length) return data; // deleted elsewhere meanwhile
    return addPeriod(start, end, today)({ ...data, periods: rest });
  };
}

export function removePeriod(start: string): VaultEdit {
  return (data) => ({ ...data, periods: data.periods.filter((p) => p.start !== start) });
}

/** Set one day's check-in, replacing what was there; an empty check-in removes the day. */
export function setDayLog(day: string, log: DayLog, today: string): VaultEdit {
  return (data) => {
    if (!DATE.test(day)) throw new VaultInputError('Pick a day.');
    if (day > today) throw new VaultInputError("You can't check in for a day that hasn't happened yet.");
    const clean = cleanDayLog(log);
    const days = { ...data.days };
    if (clean) days[day] = clean;
    else delete days[day];
    return { ...data, days };
  };
}

/** Hormonal contraception on or off: while on, predictions and cycle patterns are paused. */
export function setHormonal(on: boolean): VaultEdit {
  return (data) => ({ ...data, settings: { ...data.settings, hormonal: on || undefined } });
}

// ── The unlocked session, kept in memory only ─────────────────────────────────────────────────────
let current: VaultSession | null = null;

/** The unlocked vault for this sign-in, if it was opened during this page load. */
export function currentSession(userId: number): VaultSession | null {
  if (current && (current.userId !== userId || current.token !== tokenStore.get())) current = null;
  return current;
}

export function rememberSession(session: VaultSession | null) {
  current = session;
  listeners.forEach((fn) => fn());
}

export function lockVault() {
  if (current === null) return;
  current = null;
  listeners.forEach((fn) => fn());
}

// Pages and cards that show cycle details follow the session, so a lock (in discreet mode, whenever the tab is
// hidden) clears them at once rather than on their next render.
const listeners = new Set<() => void>();

export function subscribeVault(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

async function seal(key: CryptoKey, userId: number, data: VaultData) {
  const { iv, ciphertext } = await encryptJson(key, data, aadFor(userId));
  return { iv: toBase64(iv), ciphertext: toBase64(ciphertext) };
}

function sessionFrom(base: Omit<VaultSession, 'version' | 'updatedAt'>, saved: HerVault): VaultSession {
  return { ...base, version: saved.version, updatedAt: saved.updated_at };
}

export async function createVault(
  userId: number,
  passphrase: string,
  api: VaultApi = defaultApi,
): Promise<VaultSession> {
  if (passphrase.length < MIN_PASSPHRASE_LENGTH) {
    throw new VaultInputError(`Use at least ${MIN_PASSPHRASE_LENGTH} characters.`);
  }
  const salt = randomBytes(16);
  const key = await deriveKey(passphrase, salt, KDF_ITERATIONS);
  const data = emptyVault();
  const body: HerVaultIn = {
    scheme: VAULT_SCHEME,
    salt: toBase64(salt),
    kdf_iterations: KDF_ITERATIONS,
    ...(await seal(key, userId, data)),
    base_version: null,
  };
  const saved = await api.saveHerVault(body);
  const base = { userId, token: tokenStore.get(), key, salt: body.salt, iterations: KDF_ITERATIONS, data };
  return sessionFrom(base, saved);
}

async function decryptStored(key: CryptoKey, userId: number, stored: HerVault): Promise<VaultData> {
  return parseVaultData(await decryptJson(key, fromBase64(stored.iv), fromBase64(stored.ciphertext), aadFor(userId)));
}

export async function openVault(userId: number, passphrase: string, stored: HerVault): Promise<VaultSession> {
  if (stored.scheme !== VAULT_SCHEME) {
    throw new Error('This vault was saved by a newer version of Sakhi. Reload the page and try again.');
  }
  const key = await deriveKey(passphrase, fromBase64(stored.salt), stored.kdf_iterations);
  const data = await decryptStored(key, userId, stored); // throws WrongPassphraseError
  const base = { userId, token: tokenStore.get(), key, salt: stored.salt, iterations: stored.kdf_iterations, data };
  return sessionFrom(base, stored);
}

/** Apply an edit and save it. If another device saved first, re-apply the edit to that newer copy. */
export async function updateVault(
  session: VaultSession,
  edit: VaultEdit,
  api: VaultApi = defaultApi,
  attempts = 3,
): Promise<VaultSession> {
  let base = session;
  for (let attempt = 1; ; attempt++) {
    const data = edit(base.data);
    const body: HerVaultIn = {
      scheme: VAULT_SCHEME,
      salt: base.salt,
      kdf_iterations: base.iterations,
      ...(await seal(base.key, base.userId, data)),
      base_version: base.version,
    };
    try {
      return sessionFrom({ ...base, data }, await api.saveHerVault(body));
    } catch (e) {
      if (!(e instanceof ApiError) || e.status !== 409 || attempt >= attempts) throw e;
    }
    const latest = await api.herVault();
    // A different salt or work factor means the passphrase was changed elsewhere: this key can't open it.
    if (latest.salt !== base.salt || latest.kdf_iterations !== base.iterations) throw new VaultMovedError();
    base = sessionFrom({ ...base, data: await decryptStored(base.key, base.userId, latest) }, latest);
  }
}

/** Re-encrypt everything under a new passphrase (new salt, new key). */
export async function changePassphrase(
  session: VaultSession,
  passphrase: string,
  api: VaultApi = defaultApi,
): Promise<VaultSession> {
  if (passphrase.length < MIN_PASSPHRASE_LENGTH) {
    throw new VaultInputError(`Use at least ${MIN_PASSPHRASE_LENGTH} characters.`);
  }
  const salt = randomBytes(16);
  const key = await deriveKey(passphrase, salt, KDF_ITERATIONS);
  const body: HerVaultIn = {
    scheme: VAULT_SCHEME,
    salt: toBase64(salt),
    kdf_iterations: KDF_ITERATIONS,
    ...(await seal(key, session.userId, session.data)),
    base_version: session.version,
  };
  const saved = await api.saveHerVault(body);
  return sessionFrom({ ...session, key, salt: body.salt, iterations: KDF_ITERATIONS }, saved);
}
