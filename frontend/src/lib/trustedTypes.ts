/**
 * Trusted Types (docs/TOKEN_STORAGE.md, H4). With `require-trusted-types-for 'script'` in the CSP, the browser only
 * accepts typed values at script and HTML sinks. The app's one such sink is registering the service worker, so a
 * single policy, allowed by name in vercel.json (`trusted-types smarty-sw`), turns exactly `/sw.js` into a
 * TrustedScriptURL and refuses anything else. Browsers without Trusted Types get the plain string.
 */

interface ScriptUrlPolicy {
  createScriptURL(input: string): unknown;
}
interface TrustedTypesFactory {
  createPolicy(name: string, rules: { createScriptURL: (input: string) => string }): ScriptUrlPolicy;
}

export const SW_POLICY = 'smarty-sw';
const ALLOWED_SCRIPT_URLS = new Set(['/sw.js']);
let policy: ScriptUrlPolicy | null = null;

/** The service worker's URL, typed where the browser has Trusted Types. The policy is made once per page. */
export function serviceWorkerUrl(path = '/sw.js'): string {
  const factory = (globalThis as { trustedTypes?: TrustedTypesFactory }).trustedTypes;
  if (!factory) return path;
  policy ??= factory.createPolicy(SW_POLICY, {
    createScriptURL: (input) => {
      if (!ALLOWED_SCRIPT_URLS.has(input)) throw new TypeError(`Script URL not allowed: ${input}`);
      return input;
    },
  });
  // register() accepts a TrustedScriptURL wherever it accepts a string; TypeScript's DOM types don't know it yet.
  return policy.createScriptURL(path) as string;
}

/** Tests only: forget the policy so the next call makes a new one. */
export function resetTrustedTypesForTests(): void {
  policy = null;
}
