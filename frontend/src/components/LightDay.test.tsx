import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { TrainingProgram, User } from '@/lib/types';

const mocks = vi.hoisted(() => ({
  user: { id: 7, onboarded: true, sex: 'female', birth_year: 1998, name: 'Asha' } as User,
  session: null as null | {
    data: { periods: { start: string; end: string | null }[]; days?: Record<string, { energy?: number }> };
  },
  lightDay: vi.fn(),
}));

vi.mock('@/lib/auth', () => ({ useUser: () => mocks.user }));
vi.mock('@/her/cycle/vault', () => ({ currentSession: () => mocks.session }));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, lightDay: mocks.lightDay } };
});

const { LightDayCard } = await import('./LightDay');
const { localToday } = await import('@/lib/dates');
const { addDaysIso } = await import('@/her/cycle/predict');

const program = (changes: Partial<TrainingProgram> = {}) =>
  ({ sessions: [], today_day: 1, light_today: false, ...changes }) as unknown as TrainingProgram;

const show = (p: TrainingProgram, onChanged = vi.fn()) =>
  render(
    <MemoryRouter>
      <LightDayCard program={p} onChanged={onChanged} />
    </MemoryRouter>,
  );

describe('LightDayCard', () => {
  beforeEach(() => {
    mocks.session = null;
    mocks.lightDay.mockReset().mockResolvedValue({ light: true });
  });

  it('is hidden on a rest day unless today is already lighter', () => {
    const { container } = show(program({ today_day: null }));
    expect(container).toBeEmptyDOMElement();
  });

  it('offers a lighter day to anyone and reloads after choosing it', async () => {
    mocks.user = { ...mocks.user, sex: 'male' } as User;
    const onChanged = vi.fn();
    show(program(), onChanged);
    expect(screen.getByText('Short on sleep, sore or unwell?')).toBeInTheDocument();
    expect(screen.queryByText(/Sakhi/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Make it a lighter day' }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(mocks.lightDay).toHaveBeenCalledWith(true);
    mocks.user = { ...mocks.user, sex: 'female' } as User;
  });

  it('on a logged period day, names the day and asks about energy', () => {
    const start = addDaysIso(localToday(), -1);
    mocks.session = { data: { periods: [{ start, end: null }] } };
    show(program());
    expect(screen.getByText('Period · day 2')).toBeInTheDocument();
    expect(screen.getByText('Low on energy or crampy today?')).toBeInTheDocument();
  });

  it('when lighter, explains the easing and offers the full plan back', async () => {
    mocks.lightDay.mockResolvedValue({ light: false });
    show(program({ light_today: true }));
    expect(screen.getByText('Lighter day on')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Back to the full plan' }));
    await waitFor(() => expect(mocks.lightDay).toHaveBeenCalledWith(false));
  });

  it('points a woman without an unlocked vault to Sakhi', () => {
    show(program());
    expect(screen.getByRole('link', { name: 'Sakhi' })).toHaveAttribute('href', '/her/cycle');
  });

  it('brings the offer forward after a low-energy check-in today', () => {
    mocks.session = { data: { periods: [], days: { [localToday()]: { energy: 2 } } } };
    show(program());
    expect(screen.getByText('You checked in low on energy today')).toBeInTheDocument();
  });
});
