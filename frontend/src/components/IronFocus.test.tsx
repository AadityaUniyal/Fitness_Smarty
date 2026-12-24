import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import type { User } from '@/lib/types';

const mocks = vi.hoisted(() => ({
  user: { id: 7, onboarded: true, sex: 'female', birth_year: 1998, name: 'Asha' } as User,
  session: null as null | { data: { periods: { start: string; end: string | null }[] } },
  herNutrients: vi.fn(),
}));

vi.mock('@/lib/auth', () => ({ useUser: () => mocks.user }));
vi.mock('@/her/cycle/vault', () => ({ currentSession: () => mocks.session, subscribeVault: () => () => {} }));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, herNutrients: mocks.herNutrients } };
});

const { IronFocusCard } = await import('./IronFocus');
const { localToday } = await import('@/lib/dates');
const { addDaysIso } = await import('@/her/cycle/predict');

const show = () =>
  render(
    <MemoryRouter>
      <IronFocusCard />
    </MemoryRouter>,
  );

describe('IronFocusCard', () => {
  it('stays hidden without an unlocked vault or outside a period', () => {
    expect(show().container).toBeEmptyDOMElement();
    mocks.session = { data: { periods: [{ start: addDaysIso(localToday(), -10), end: null }] } };
    expect(show().container).toBeEmptyDOMElement();
    expect(mocks.herNutrients).not.toHaveBeenCalled();
  });

  it("on a period day, shows today's iron against the allowance", async () => {
    mocks.session = { data: { periods: [{ start: addDaysIso(localToday(), -2), end: null }] } };
    mocks.herNutrients.mockResolvedValue({
      days: 1,
      nutrients: [{ key: 'iron_mg', label: 'Iron', unit: 'mg', ear: 15, rda: 29, average: 6.5, days_at_ear: 0 }],
      daily: [{ date: localToday(), kcal: 900, iron_mg: 6.5, calcium_mg: 300, folate_ug: 100 }],
    });
    show();
    expect(screen.getByText('Period · day 3')).toBeInTheDocument();
    expect(await screen.findByText('6.5 mg', undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText(/of 29 mg iron so far/)).toBeInTheDocument();
    expect(mocks.herNutrients).toHaveBeenCalledWith(1);
  });
});
