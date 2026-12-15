import { latestAdultBirthYear } from '@/lib/age';
import type { User } from '@/lib/types';

/**
 * Mirrors the server's gate (backend/app/her/service.py) so the entry point is shown only to people who can use
 * it. The server checks again on every request; this only decides whether to show a link.
 */
export function canOpenSakhi(user: User, today = new Date()): boolean {
  return (
    user.onboarded && user.sex === 'female' && user.birth_year !== null && user.birth_year <= latestAdultBirthYear(today)
  );
}
