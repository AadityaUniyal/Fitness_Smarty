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

export interface VaultData {
  v: 1;
  periods: Period[]; // sorted by start, no overlaps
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
  return { v: 1, periods: [] };
}

/** Check what came out of decryption: it was written by this code, but maybe an older or newer version of it. */
export function parseVaultData(value: unknown): VaultData {
  const data = value as Partial<VaultData> | null;
  if (!data || data.v !== 1 || !Array.isArray(data.periods)) {
    throw new Error('This vault was saved by a different version of Sakhi. Reload the page and try again.');
  }
  const periods = data.periods
    .filter((p): p is Period => !!p && typeof p.start === 'string' && DATE.test(p.start))
    .map((p) => ({ start: p.start, end: typeof p.end === 'string' && DATE.test(p.end) ? p.end : null }));
  return { v: 1, periods: sortPeriods(periods) };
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

// ── The unlocked session, kept in memory only ─────────────────────────────────────────────────────
let current: VaultSession | null = null;

/** The unlocked vault for this sign-in, if it was opened during this page load. */
export function currentSession(userId: number): VaultSession | null {
  if (current && (current.userId !== userId || current.token !== tokenStore.get())) current = null;
  return current;
}

export function rememberSession(session: VaultSession | null) {
  current = session;
}

export function lockVault() {
  current = null;
}

async function seal(key: CryptoKey, userId: number, data: VaultData) {
  const { iv, ciphertext } = await encryptJson(key, data, aadFor(userId));
  return { iv: toBase64(iv), ciphertext: toBase64(ciphertext) };
}

function sessionFrom(base: Omit<VaultSession, 'version' | 'updatedAt'>, saved: HerVault): VaultSession {
  return { ...base, version: saved.version, updatedAt: saved.updated_at };
}

export async function createVault(userId: number, passphrase: string, api: VaultApi = defaultApi): Promise<VaultSession> {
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
