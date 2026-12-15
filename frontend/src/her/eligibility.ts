import type { User } from '@/lib/types';

/**
 * Mirrors the server's gate (backend/app/her/service.py) so the entry point is shown only to people who can use
 * it. The server checks again on every request; this only decides whether to show a link.
 * Birth year alone can't separate 17 from 18, so a 19-year gap is needed: everyone let in is 18 on every day.
 */
export const MIN_YEAR_GAP = 19;

export function canOpenSakhi(user: User, today = new Date()): boolean {
  return (
    user.onboarded && user.sex === 'female' && user.birth_year !== null && today.getFullYear() - user.birth_year >= MIN_YEAR_GAP
  );
}
