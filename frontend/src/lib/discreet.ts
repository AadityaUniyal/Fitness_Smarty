import { useSyncExternalStore } from 'react';

/**
 * Discreet mode: a per-device choice, for a shared phone or a screen others can see. Sakhi shows up under a neutral
 * name, cycle details outside Sakhi are hidden, predictions stay blurred until tapped, and the cycle vault locks
 * whenever the tab is hidden. It is kept on this device only (localStorage), never sent to the server.
 */
const KEY = 'smarty.discreet';
const EVENT = 'smarty:discreet';

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
}

export function setDiscreet(on: boolean) {
  try {
    if (on) localStorage.setItem(KEY, '1');
    else localStorage.removeItem(KEY);
  } catch {
    // Storage blocked (private mode): the choice just doesn't stick.
  }
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(onChange: () => void) {
  const onStorage = (e: StorageEvent) => e.key === KEY && onChange();
  window.addEventListener(EVENT, onChange);
  window.addEventListener('storage', onStorage); // another tab changed it
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener('storage', onStorage);
  };
}

export function useDiscreet(): boolean {
  return useSyncExternalStore(subscribe, read, () => false);
}

/** The neutral name Sakhi goes by in discreet mode. */
export const DISCREET_NAME = 'Wellness';
