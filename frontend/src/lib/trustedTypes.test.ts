import { afterEach, describe, expect, it, vi } from 'vitest';
import { SW_POLICY, resetTrustedTypesForTests, serviceWorkerUrl } from './trustedTypes';

type Rules = { createScriptURL: (input: string) => string };

afterEach(() => {
  resetTrustedTypesForTests();
  delete (globalThis as { trustedTypes?: unknown }).trustedTypes;
});

function fakeTrustedTypes() {
  const createPolicy = vi.fn((_name: string, rules: Rules) => ({
    createScriptURL: (input: string) => ({ typed: rules.createScriptURL(input) }),
  }));
  (globalThis as { trustedTypes?: unknown }).trustedTypes = { createPolicy };
  return createPolicy;
}

describe('serviceWorkerUrl', () => {
  it('returns the plain path where the browser has no Trusted Types', () => {
    expect(serviceWorkerUrl()).toBe('/sw.js');
  });

  it('types the worker URL through one named policy, made once', () => {
    const createPolicy = fakeTrustedTypes();
    expect(serviceWorkerUrl()).toEqual({ typed: '/sw.js' });
    expect(serviceWorkerUrl()).toEqual({ typed: '/sw.js' });
    expect(createPolicy).toHaveBeenCalledTimes(1);
    expect(createPolicy.mock.calls[0][0]).toBe(SW_POLICY);
  });

  it('refuses any other script URL', () => {
    fakeTrustedTypes();
    expect(() => serviceWorkerUrl('https://evil.example/x.js')).toThrow(/not allowed/);
  });
});
