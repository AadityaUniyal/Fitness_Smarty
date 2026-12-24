import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { PlannedExercise } from '@/lib/types';

const mocks = vi.hoisted(() => ({ sendExerciseFeedback: vi.fn() }));

vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, sendExerciseFeedback: mocks.sendExerciseFeedback } };
});

const { ExerciseCard } = await import('./Train');

const exercise = (changes: Partial<PlannedExercise> = {}) =>
  ({
    slot: 'full_a:squat',
    key: 'leg_press',
    name: 'Leg press',
    primary: 'quads',
    secondary: [],
    equipment: 'gym',
    loaded: true,
    cue: 'Feet flat.',
    sets: 3,
    reps_low: 8,
    reps_high: 12,
    rir: 2,
    rest_s: 120,
    prescription: { weight_kg: null, reps: 10, rir: 2, basis: 'first_time', reason: 'First time: find a weight.' },
    last: null,
    logged_today: null,
    e1rm: null,
    alternatives: [],
    ...changes,
  }) as unknown as PlannedExercise;

const show = (x: PlannedExercise) =>
  render(
    <MemoryRouter>
      <ExerciseCard exercise={x} onSaved={vi.fn()} onChart={vi.fn()} />
    </MemoryRouter>,
  );

describe('ExerciseCard and ratings', () => {
  beforeEach(() => {
    mocks.sendExerciseFeedback.mockReset().mockResolvedValue({ avoided: false, message: null });
  });

  it('says when past ratings picked the exercise', () => {
    show(exercise({ from_ratings: true }));
    expect(screen.getByText(/Picked from your ratings/)).toBeInTheDocument();
  });

  it('says nothing when the usual first choice stands', () => {
    show(exercise({ from_ratings: false }));
    expect(screen.queryByText(/Picked from your ratings/)).toBeNull();
  });

  it('explains what a turn-down does', async () => {
    show(exercise());
    fireEvent.click(screen.getByRole('button', { name: /Log sets here/ }));
    fireEvent.click(screen.getByRole('button', { name: "Didn't like" }));
    await waitFor(() => expect(screen.getByText(/move down the list for this slot from tomorrow/)).toBeInTheDocument());
    expect(mocks.sendExerciseFeedback).toHaveBeenCalledWith('leg_press', 'full_a:squat', 'disliked');
  });
});
