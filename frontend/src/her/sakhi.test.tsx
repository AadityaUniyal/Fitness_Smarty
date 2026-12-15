import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { HerNutrients, User } from '@/lib/types';

const mocks = vi.hoisted(() => ({ herStatus: vi.fn(), herNutrients: vi.fn() }));

vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, herStatus: mocks.herStatus, herNutrients: mocks.herNutrients } };
});

const { canOpenSakhi } = await import('./eligibility');
const { SakhiLayout } = await import('./SakhiLayout');
const { NourishPage } = await import('./Nourish');

const woman = { onboarded: true, sex: 'female', birth_year: 1998 } as User;

describe('canOpenSakhi', () => {
  const jan2026 = new Date(2026, 0, 1);
  it('lets in adult women only', () => {
    expect(canOpenSakhi(woman, jan2026)).toBe(true);
    expect(canOpenSakhi({ ...woman, sex: 'male' }, jan2026)).toBe(false);
    expect(canOpenSakhi({ ...woman, onboarded: false }, jan2026)).toBe(false);
    expect(canOpenSakhi({ ...woman, birth_year: null }, jan2026)).toBe(false);
  });
  it('needs a 19-year gap, so nobody under 18 gets in on any day of the year', () => {
    expect(canOpenSakhi({ ...woman, birth_year: 2007 }, jan2026)).toBe(true);
    expect(canOpenSakhi({ ...woman, birth_year: 2008 }, new Date(2026, 11, 31))).toBe(false);
  });
});

const SUMMARY: HerNutrients = {
  days: 7,
  logged_days: 2,
  coverage: 0.6,
  source: 'ICMR-NIN 2020, Table 4 (Females)',
  nutrients: [
    { key: 'iron_mg', label: 'Iron', unit: 'mg', ear: 15, rda: 29, average: 9.5, days_at_ear: 0 },
    { key: 'calcium_mg', label: 'Calcium', unit: 'mg', ear: 800, rda: 1000, average: 850, days_at_ear: 1 },
    { key: 'folate_ug', label: 'Folate', unit: 'µg', ear: 180, rda: 220, average: 200, days_at_ear: 2 },
  ],
  daily: [
    { date: '2026-12-14', kcal: 1500, iron_mg: 8, calcium_mg: 700, folate_ug: 190 },
    { date: '2026-12-15', kcal: 1700, iron_mg: 11, calcium_mg: 1000, folate_ug: 210 },
  ],
};

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/her" element={<SakhiLayout />}>
          <Route path="nourish" element={<NourishPage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('Sakhi', () => {
  beforeEach(() => {
    mocks.herStatus.mockReset();
    mocks.herNutrients.mockReset();
  });

  it("shows the server's reason and nothing else when someone isn't eligible", async () => {
    mocks.herStatus.mockResolvedValue({ eligible: false, reason: 'Sakhi is for adults: born in 2007 or earlier.' });
    renderAt('/her/nourish');
    expect(await screen.findByText('Sakhi is for adults: born in 2007 or earlier.')).toBeInTheDocument();
    expect(mocks.herNutrients).not.toHaveBeenCalled();
    expect(screen.queryByRole('navigation', { name: 'Sakhi' })).not.toBeInTheDocument();
  });

  it('shows each nutrient against its EAR and warns when coverage is low', async () => {
    mocks.herStatus.mockResolvedValue({ eligible: true, reason: null });
    mocks.herNutrients.mockResolvedValue(SUMMARY);
    renderAt('/her/nourish');
    expect(await screen.findByText('5.5 mg short of the average requirement')).toBeInTheDocument();
    expect(screen.getAllByText('At or above the average requirement')).toHaveLength(2);
    expect(screen.getByText(/Only 60% of the calories/)).toBeInTheDocument();
    expect(screen.getByText('1 of 2 logged days reached the EAR.')).toBeInTheDocument();
    expect(mocks.herNutrients).toHaveBeenCalledWith(7);
  });
});
