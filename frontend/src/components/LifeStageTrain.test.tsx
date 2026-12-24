import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AfterBirth, HerStatus, TrainingProgram, User } from '@/lib/types';

const mocks = vi.hoisted(() => ({
  user: { id: 7, onboarded: true, sex: 'female', birth_year: 1975, name: 'Asha' } as User,
  herStatus: vi.fn(),
}));

vi.mock('@/lib/auth', () => ({ useUser: () => mocks.user }));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, herStatus: mocks.herStatus } };
});

const { LifeStageTrainCard } = await import('./LifeStageTrain');

const program = (after_birth: AfterBirth | null = null, sessions = 3) =>
  ({ sessions: Array.from({ length: sessions }, () => ({})), after_birth }) as unknown as TrainingProgram;

const back = (changes: Partial<AfterBirth>): AfterBirth => ({
  phase: 'recovery',
  week: null,
  weeks_since_birth: 4,
  cleared_on: null,
  running_from: '2027-02-01',
  running_ok: false,
  ...changes,
});

const status = (kind: string | null): HerStatus =>
  ({
    eligible: true,
    reason: null,
    life_stage: kind ? { kind, on: null, active: true, label: kind, energy_kcal: 0, protein_g: 0, note: null } : null,
  }) as HerStatus;

const show = (p: TrainingProgram) =>
  render(
    <MemoryRouter>
      <LifeStageTrainCard program={p} />
    </MemoryRouter>,
  );

describe('LifeStageTrainCard', () => {
  beforeEach(() => mocks.herStatus.mockReset().mockResolvedValue(status(null)));

  it('shows nothing without a life stage', async () => {
    const { container } = show(program());
    await vi.waitFor(() => expect(mocks.herStatus).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it('asks for the postnatal check before lifting, with the running date', () => {
    show(program(back({})));
    expect(screen.getByText('Gentle until your postnatal check')).toBeInTheDocument();
    expect(screen.getByText('4 weeks since the birth')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Add the date in Sakhi' })).toHaveAttribute('href', '/her/stage');
    expect(screen.getByText(/not before .*1 February/)).toBeInTheDocument();
  });

  it('in discreet mode, says the plan is eased without saying why', () => {
    localStorage.setItem('smarty.discreet', '1');
    show(program(back({})));
    expect(screen.getByText('Eased for now')).toBeInTheDocument();
    expect(screen.queryByText(/birth/)).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Details in Wellness' })).toHaveAttribute('href', '/her/stage');
    localStorage.removeItem('smarty.discreet');
  });

  it('counts the weeks of easing in, and goes quiet once running is fine too', () => {
    const { unmount } = show(program(back({ phase: 'rebuild', week: 3, weeks_since_birth: 12, running_ok: true })));
    expect(screen.getByText('Week 3 of 6: easing back in')).toBeInTheDocument();
    expect(screen.queryByText(/not before/)).not.toBeInTheDocument();
    unmount();
    const { container } = show(program(back({ phase: 'done', running_ok: true })));
    expect(container).toBeEmptyDOMElement();
  });

  it('explains strength for bones around menopause and checks the days a week', async () => {
    mocks.herStatus.mockResolvedValue(status('postmenopause'));
    show(program(null, 1));
    expect(await screen.findByText('Lifting helps protect your bones now')).toBeInTheDocument();
    expect(screen.getByText(/1 strength day a week. A second day/)).toBeInTheDocument();
  });
});
