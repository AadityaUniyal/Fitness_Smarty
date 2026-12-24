import { useSyncExternalStore } from 'react';
import { currentSession, subscribeVault, type VaultSession } from './vault';

/** The unlocked cycle vault for this user, re-rendering when it is opened, saved or locked. */
export function useVaultSession(userId: number): VaultSession | null {
  return useSyncExternalStore(
    subscribeVault,
    () => currentSession(userId),
    () => null,
  );
}
