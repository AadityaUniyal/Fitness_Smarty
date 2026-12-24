import { describe, expect, it } from 'vitest';
import { ApiError } from '@/lib/api';
import type { HerVault, HerVaultIn } from '@/lib/types';
import {
  aadFor,
  decryptJson,
  deriveKey,
  encryptJson,
  fromBase64,
  pad,
  PAD_BYTES,
  randomBytes,
  toBase64,
  unpad,
  VaultTooLargeError,
  WrongPassphraseError,
} from './crypto';
import {
  addPeriod,
  changePassphrase,
  createVault,
  openVault,
  parseVaultData,
  removePeriod,
  setDayLog,
  setHormonal,
  setPeriodEnd,
  updateVault,
  VaultInputError,
  VaultMovedError,
  type VaultApi,
} from './vault';

/** An in-memory stand-in for the server's compare-and-swap vault endpoint. */
function fakeServer() {
  let stored: HerVault | null = null;
  const saves: HerVaultIn[] = [];
  const api: VaultApi = {
    herVault: async () => {
      if (!stored) throw new ApiError(404, 'No vault yet');
      return stored;
    },
    saveHerVault: async (body) => {
      if (body.base_version !== (stored?.version ?? null)) throw new ApiError(409, 'changed');
      saves.push(body);
      const { base_version: _, ...fields } = body;
      stored = { ...fields, version: (stored?.version ?? 0) + 1, updated_at: new Date().toISOString() };
      return stored;
    },
  };
  return { api, saves, get: () => stored! };
}

describe('crypto', () => {
  it('round-trips and pads to whole KiB with a length prefix', async () => {
    const key = await deriveKey('a long passphrase', randomBytes(16), 1000);
    const sealed = await encryptJson(key, { hello: 'नमस्ते' }, aadFor(7));
    expect(sealed.ciphertext.length).toBe(PAD_BYTES + 16); // one KiB plus the GCM tag
    expect(await decryptJson(key, sealed.iv, sealed.ciphertext, aadFor(7))).toEqual({ hello: 'नमस्ते' });
    const data = new TextEncoder().encode('x'.repeat(PAD_BYTES));
    expect(pad(data).length).toBe(2 * PAD_BYTES);
    expect(Array.from(unpad(pad(data)))).toEqual(Array.from(data));
    expect(() => pad(new Uint8Array(64 * 1024))).toThrow(VaultTooLargeError);
  });

  it('uses a fresh IV every time', async () => {
    const key = await deriveKey('a long passphrase', randomBytes(16), 1000);
    const a = await encryptJson(key, { x: 1 }, aadFor(1));
    const b = await encryptJson(key, { x: 1 }, aadFor(1));
    expect(toBase64(a.iv)).not.toBe(toBase64(b.iv));
    expect(toBase64(a.ciphertext)).not.toBe(toBase64(b.ciphertext));
  });

  it('refuses a wrong passphrase, another account, and tampering', async () => {
    const salt = randomBytes(16);
    const key = await deriveKey('right passphrase', salt, 1000);
    const sealed = await encryptJson(key, { x: 1 }, aadFor(1));
    const wrong = await deriveKey('wrong passphrase', salt, 1000);
    await expect(decryptJson(wrong, sealed.iv, sealed.ciphertext, aadFor(1))).rejects.toThrow(WrongPassphraseError);
    await expect(decryptJson(key, sealed.iv, sealed.ciphertext, aadFor(2))).rejects.toThrow(WrongPassphraseError);
    const tampered = sealed.ciphertext.slice();
    tampered[5] ^= 1;
    await expect(decryptJson(key, sealed.iv, tampered, aadFor(1))).rejects.toThrow(WrongPassphraseError);
  });

  it('base64 round-trips every byte value', () => {
    const all = Uint8Array.from({ length: 256 }, (_, i) => i);
    expect(Array.from(fromBase64(toBase64(all)))).toEqual(Array.from(all));
  });
});

// Each test derives keys at the real 600k PBKDF2 iterations, which can pass 5 s when the suite runs in parallel.
describe('vault', { timeout: 30_000 }, () => {
  it('creates, saves and reopens; the server only ever sees ciphertext', async () => {
    const server = fakeServer();
    let session = await createVault(1, 'correct horse battery', server.api);
    session = await updateVault(session, addPeriod('2026-11-02', '2026-11-06', '2026-12-16'), server.api);
    expect(session.version).toBe(2);
    for (const body of server.saves) expect(JSON.stringify(body)).not.toContain('2026-11-02');
    const reopened = await openVault(1, 'correct horse battery', server.get());
    expect(reopened.data.periods).toEqual([{ start: '2026-11-02', end: '2026-11-06' }]);
    await expect(openVault(1, 'wrong horse battery', server.get())).rejects.toThrow(WrongPassphraseError);
    await expect(openVault(2, 'correct horse battery', server.get())).rejects.toThrow(WrongPassphraseError);
  });

  it('rejects short passphrases', async () => {
    await expect(createVault(1, 'short', fakeServer().api)).rejects.toThrow(VaultInputError);
  });

  it('re-applies an edit on top of a save made on another device', async () => {
    const server = fakeServer();
    const phone = await createVault(1, 'correct horse battery', server.api);
    const laptop = await openVault(1, 'correct horse battery', server.get());
    await updateVault(phone, addPeriod('2026-10-05', null, '2026-12-16'), server.api);
    const merged = await updateVault(laptop, addPeriod('2026-11-02', null, '2026-12-16'), server.api);
    expect(merged.data.periods.map((p) => p.start)).toEqual(['2026-10-05', '2026-11-02']);
    expect(merged.version).toBe(3);
  });

  it('stops when the passphrase was changed elsewhere', async () => {
    const server = fakeServer();
    const phone = await createVault(1, 'correct horse battery', server.api);
    const laptop = await openVault(1, 'correct horse battery', server.get());
    await changePassphrase(phone, 'a brand new passphrase', server.api);
    await expect(updateVault(laptop, removePeriod('2026-10-05'), server.api)).rejects.toThrow(VaultMovedError);
    await expect(openVault(1, 'correct horse battery', server.get())).rejects.toThrow(WrongPassphraseError);
    expect((await openVault(1, 'a brand new passphrase', server.get())).data.periods).toEqual([]);
  });
});

describe('period edits', () => {
  const today = '2026-12-16';
  const base = { v: 2 as const, periods: [{ start: '2026-11-02', end: '2026-11-06' }], days: {}, settings: {} };

  it('keeps periods sorted and refuses overlaps, duplicates and the future', () => {
    const next = addPeriod('2026-10-05', '2026-10-09', today)(base);
    expect(next.periods.map((p) => p.start)).toEqual(['2026-10-05', '2026-11-02']);
    expect(() => addPeriod('2026-11-02', null, today)(base)).toThrow('already logged');
    expect(() => addPeriod('2026-11-04', null, today)(base)).toThrow('overlaps');
    expect(() => addPeriod('2026-10-30', '2026-11-03', today)(base)).toThrow('overlaps');
    expect(() => addPeriod('2026-12-20', null, today)(base)).toThrow('future');
    expect(() => addPeriod('2026-12-10', '2026-12-09', today)(base)).toThrow('before');
  });

  it('sets an end day and removes a period', () => {
    expect(setPeriodEnd('2026-11-02', '2026-11-07', today)(base).periods[0].end).toBe('2026-11-07');
    expect(removePeriod('2026-11-02')(base).periods).toEqual([]);
  });
});

describe('vault data versions', () => {
  it('reads a version 1 vault and upgrades it to version 2', () => {
    const data = parseVaultData({ v: 1, periods: [{ start: '2026-11-02', end: null }] });
    expect(data).toEqual({ v: 2, periods: [{ start: '2026-11-02', end: null }], days: {}, settings: {} });
  });

  it('keeps well-formed day logs and drops anything malformed', () => {
    const data = parseVaultData({
      v: 2,
      periods: [],
      days: {
        '2026-12-01': { energy: 2, flow: 'heavy', symptoms: ['cramps', 'cramps', 'made_up', 'bloating'] },
        '2026-12-02': { energy: 9, flow: 'torrential' },
        'not-a-date': { energy: 3 },
      },
      settings: { hormonal: true },
    });
    expect(data.days).toEqual({ '2026-12-01': { energy: 2, flow: 'heavy', symptoms: ['bloating', 'cramps'] } });
    expect(data.settings.hormonal).toBe(true);
  });

  it('refuses a version it does not know rather than guessing', () => {
    expect(() => parseVaultData({ v: 3, periods: [] })).toThrow(/different version/);
  });
});

describe('day check-ins', () => {
  const empty = parseVaultData({ v: 2, periods: [], days: {}, settings: {} });

  it('saves, replaces and clears a day', () => {
    let data = setDayLog('2026-12-20', { energy: 2, symptoms: ['cramps'] }, '2026-12-24')(empty);
    expect(data.days['2026-12-20']).toEqual({ energy: 2, symptoms: ['cramps'] });
    data = setDayLog('2026-12-20', { energy: 4 }, '2026-12-24')(data);
    expect(data.days['2026-12-20']).toEqual({ energy: 4 });
    data = setDayLog('2026-12-20', {}, '2026-12-24')(data);
    expect(data.days).toEqual({});
  });

  it('refuses days in the future', () => {
    expect(() => setDayLog('2026-12-25', { energy: 3 }, '2026-12-24')(empty)).toThrow(VaultInputError);
  });

  it('turns the contraception setting on and off', () => {
    const on = setHormonal(true)(empty);
    expect(on.settings.hormonal).toBe(true);
    expect(setHormonal(false)(on).settings.hormonal).toBeUndefined();
  });
});
