import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { addDays, localToday } from '@/lib/dates';
import type { WorkoutLog } from '@/lib/types';
import { WorkoutHistory } from './WorkoutHistory';

const mocks = vi.hoisted(() => ({ trainingLog: vi.fn() }));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, trainingLog: mocks.trainingLog } };
});

// recharts needs a measured container; jsdom has none, so give charts a fixed size.
vi.mock('recharts', async (importOriginal) => {
  const real = await importOriginal<typeof import('recharts')>();
  return {
    ...real,
    ResponsiveContainer: ({ children }: { children: React.ReactElement }) => <div style={{ width: 400, height: 200 }}>{children}</div>,
  };
});

function monday(iso: string) {
  const d = new Date(`${iso}T00:00:00`);
  return addDays(iso, -((d.getDay() + 6) % 7));
}

function log(overrides: Partial<WorkoutLog> = {}): WorkoutLog {
  const thisMonday = monday(localToday());
  const yesterday = addDays(localToday(), -1);
  return {
    weeks: Array.from({ length: 12 }, (_, i) => ({
      start: addDays(thisMonday, (i - 11) * 7),
      sessions: i === 11 ? 1 : 3,
      sets: i === 11 ? 6 : 18,
      volume_kg: 5000,
      muscles: (i === 11 ? { chest: 4, triceps: 2 } : { chest: 6, back: 6 }) as Record<string, number>,
    })),
    days: [
      {
        date: yesterday,
        sets: 6,
        volume_kg: 2880,
        kcal: 140,
        exercises: [
          { key: 'bench_press', name: 'Barbell bench press', primary: 'chest', sets: 3, best: { weight_kg: 60, reps: 8 }, volume_kg: 1440 },
          { key: 'chin_up', name: 'Chin-up', primary: 'back', sets: 3, best: { weight_kg: null, reps: 7 }, volume_kg: 0 },
        ],
      },
    ],
    planned_per_week: 3,
    streak_weeks: 7,
    total_sessions: 34,
    ...overrides,
  };
}

describe('WorkoutHistory', () => {
  beforeEach(() => mocks.trainingLog.mockReset());

  it('shows the streak, this week, all-time sessions and each session', async () => {
    mocks.trainingLog.mockResolvedValue(log());
    render(<WorkoutHistory />);
    expect(await screen.findByText('Weeks in a row with all 3 sessions done')).toBeInTheDocument();
    expect(screen.getByText('2 to go this week')).toBeInTheDocument();
    expect(screen.getByText('Best week in the last 12: 3 sessions')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /1 training days in the last 12 weeks/ })).toBeInTheDocument();
    expect(screen.getByText('Yesterday')).toBeInTheDocument();
    expect(screen.getByText('3 × 60 kg × 8')).toBeInTheDocument();
    expect(screen.getByText('3 × 7 reps')).toBeInTheDocument();
    expect(screen.getByText('~140 kcal')).toBeInTheDocument();
  });

  it('says how to start when nothing is logged', async () => {
    mocks.trainingLog.mockResolvedValue(log({ days: [], total_sessions: 0, streak_weeks: 0 }));
    render(<WorkoutHistory />);
    expect(await screen.findByText('No workouts logged yet')).toBeInTheDocument();
  });
});
