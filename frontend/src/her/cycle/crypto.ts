// End-to-end encryption for Sakhi's vault, with the browser's WebCrypto API.
//
// A passphrase becomes an AES-256-GCM key through PBKDF2-HMAC-SHA256 (600,000 iterations, the OWASP Password
// Storage Cheat Sheet's recommendation for that hash) and a random 16-byte salt. Each save uses a fresh random
// 12-byte IV. The key is created non-extractable and is held in memory only; neither it nor the passphrase is
// ever sent anywhere.
//
// The plaintext is padded to whole KiB before encryption so the stored size says little about how much was
// logged, and the user's id is bound in as additional authenticated data, so a vault copied into another
// account fails to decrypt instead of being read as that account's.

export const VAULT_SCHEME = 'pbkdf2-sha256+aes-256-gcm/v1';
export const KDF_ITERATIONS = 600_000;
export const PAD_BYTES = 1024;
export const MAX_PLAINTEXT_BYTES = 64 * 1024;
const LENGTH_PREFIX = 4;

export class WrongPassphraseError extends Error {
  constructor() {
    super("That passphrase doesn't open this vault.");
    this.name = 'WrongPassphraseError';
  }
}

export class VaultTooLargeError extends Error {
  constructor() {
    super('Your Sakhi data has grown past the 64 KB limit.');
    this.name = 'VaultTooLargeError';
  }
}

export function toBase64(bytes: Uint8Array): string {
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

export function fromBase64(text: string): Uint8Array {
  const binary = atob(text);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

export function randomBytes(length: number): Uint8Array {
  return crypto.getRandomValues(new Uint8Array(length));
}

export function aadFor(userId: number): Uint8Array {
  return new TextEncoder().encode(`sakhi-vault:v1:user:${userId}`);
}

export async function deriveKey(passphrase: string, salt: Uint8Array, iterations = KDF_ITERATIONS): Promise<CryptoKey> {
  const material = await crypto.subtle.importKey('raw', new TextEncoder().encode(passphrase.normalize('NFC')), 'PBKDF2', false, [
    'deriveKey',
  ]);
  return crypto.subtle.deriveKey(
    { name: 'PBKDF2', hash: 'SHA-256', salt, iterations },
    material,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt'],
  );
}

/** Length-prefix the bytes and zero-pad them to a whole number of KiB. */
export function pad(data: Uint8Array): Uint8Array {
  const used = LENGTH_PREFIX + data.length;
  const size = Math.max(PAD_BYTES, Math.ceil(used / PAD_BYTES) * PAD_BYTES);
  if (size > MAX_PLAINTEXT_BYTES) throw new VaultTooLargeError();
  const out = new Uint8Array(size);
  new DataView(out.buffer).setUint32(0, data.length);
  out.set(data, LENGTH_PREFIX);
  return out;
}

export function unpad(padded: Uint8Array): Uint8Array {
  const length = new DataView(padded.buffer, padded.byteOffset, padded.byteLength).getUint32(0);
  if (length > padded.length - LENGTH_PREFIX) throw new Error('The vault is damaged.');
  return padded.slice(LENGTH_PREFIX, LENGTH_PREFIX + length);
}

export async function encryptJson(
  key: CryptoKey,
  value: unknown,
  aad: Uint8Array,
): Promise<{ iv: Uint8Array; ciphertext: Uint8Array }> {
  const iv = randomBytes(12);
  const plaintext = pad(new TextEncoder().encode(JSON.stringify(value)));
  const sealed = await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: aad }, key, plaintext);
  return { iv, ciphertext: new Uint8Array(sealed) };
}

export async function decryptJson<T>(key: CryptoKey, iv: Uint8Array, ciphertext: Uint8Array, aad: Uint8Array): Promise<T> {
  let opened: ArrayBuffer;
  try {
    opened = await crypto.subtle.decrypt({ name: 'AES-GCM', iv, additionalData: aad }, key, ciphertext);
  } catch {
    // GCM can't tell a wrong key from tampered data; both mean "this key doesn't open it".
    throw new WrongPassphraseError();
  }
  return JSON.parse(new TextDecoder().decode(unpad(new Uint8Array(opened)))) as T;
}
