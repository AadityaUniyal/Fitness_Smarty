import { describe, expect, it } from 'vitest';
import type { PlannedExercise, PlannedSession } from './types';
import {
  addSet,
  completeSet,
  editSet,
  goToExercise,
  loadLocal,
  nextLoad,
  saveLocal,
  setSave,
  setsToSave,
  startWorkout,
  summarise,
} from './workout';

function exercise(over: Partial<PlannedExercise> = {}): PlannedExercise {
  return {
    slot: 'a',
    key: 'squat',
    name: 'Back squat',
    primary: 'quads',
    secondary: [],
    equipment: 'gym',
    loaded: true,
    increment_kg: 2.5,
    cue: 'Brace',
    sets: 3,
    reps_low: 8,
    reps_high: 12,
    rir: 2,
    rest_s: 90,
    prescription: { weight_kg: 60, reps: 10, rir: 2, basis: 'rir_rule', reason: '' },
    last: null,
    logged_today: null,
    e1rm: { date: '2026-12-10', e1rm: 75, low: 70, high: 80 },
    alternatives: [],
    kcal_per_set: 8,
    ...over,
  };
}

const session = (exercises: PlannedExercise[]): PlannedSession => ({
  day: 1,
  template: 'full_a',
  name: 'Full body A',
  minutes: 45,
  exercises,
});

const T0 = 1_000_000;

describe('live workout', () => {
  it('starts from the prescription', () => {
    const w = startWorkout(session([exercise()]), '2026-12-18', T0);
    expect(w.exercises[0].sets).toHaveLength(3);
    expect(w.exercises[0].sets[0]).toMatchObject({ weight_kg: 60, reps: 10, rir: 2, done: false });
    expect([w.ex, w.set]).toEqual([0, 0]);
  });

  it('a harder set lowers the next load, an easier one raises it, within 10% of the plan', () => {
    const x = startWorkout(session([exercise()]), '2026-12-18').exercises[0];
    expect(nextLoad(x, 60, 0)).toBe(57.5); // 2 reps under target: -5%
    expect(nextLoad(x, 60, 4)).toBe(62.5); // 2 reps over: +5%
    expect(nextLoad(x, 60, 2)).toBe(60);
    expect(nextLoad(x, 66, 6)).toBe(65); // capped at +10% of 60, rounded to the step
  });

  it('completing a set moves on, starts the rest timer and explains a load change', () => {
    let w = startWorkout(session([exercise(), exercise({ key: 'row', name: 'Row', slot: 'b' })]), '2026-12-18', T0);
    w = editSet(w, { rir: 0 });
    const r = completeSet(w, T0);
    expect(r.finishedExercise).toBeNull();
    expect([r.workout.ex, r.workout.set]).toEqual([0, 1]);
    expect(r.workout.restUntil).toBe(T0 + 90_000);
    expect(r.workout.exercises[0].sets[1].weight_kg).toBe(57.5);
    expect(r.workout.exercises[0].note).toMatch(/Harder than planned/);
  });

  it('reports an exercise as finished after its last set and the workout after the last exercise', () => {
    let w = startWorkout(session([exercise({ sets: 1 })]), '2026-12-18', T0);
    const r = completeSet(w, T0 + 60_000);
    expect(r.finishedExercise).toBe(0);
    w = r.workout;
    expect(w.finishedAt).toBe(T0 + 60_000);
    expect(w.restUntil).toBeNull();
    expect(setsToSave(w.exercises[0])).toEqual([{ weight_kg: 60, reps: 10, rir: 2 }]);
  });

  it('bodyweight exercises add a rep when a set is easy', () => {
    let w = startWorkout(
      session([
        exercise({
          loaded: false,
          increment_kg: 0,
          prescription: { weight_kg: null, reps: 10, rir: 2, basis: 'reps', reason: '' },
        }),
      ]),
      '2026-12-18',
    );
    w = editSet(w, { rir: 5 });
    w = completeSet(w).workout;
    expect(w.exercises[0].sets[1].reps).toBe(11);
  });

  it('can jump between exercises and add a set', () => {
    let w = startWorkout(session([exercise(), exercise({ key: 'row', name: 'Row', slot: 'b' })]), '2026-12-18');
    w = goToExercise(w, 1);
    expect(w.ex).toBe(1);
    w = addSet(w);
    expect(w.exercises[1].sets).toHaveLength(4);
    expect(w.set).toBe(3);
  });

  it('a set done after an exercise was saved makes it unsaved again', () => {
    let w = startWorkout(session([exercise()]), '2026-12-18');
    w = setSave(w, 0, 'saved');
    w = completeSet(w, T0).workout;
    expect(w.exercises[0].save).toBe('idle');
  });

  it('summarises volume, calories and new records', () => {
    let w = startWorkout(session([exercise({ sets: 2 })]), '2026-12-18', T0);
    w = editSet(w, { weight_kg: 70, reps: 10, rir: 2 }); // e1RM 70 * (1 + 12/30) = 98 > 75
    w = completeSet(w, T0).workout;
    w = completeSet(w, T0 + 30 * 60_000).workout;
    const s = summarise(w);
    expect(s.sets).toBe(2);
    expect(s.minutes).toBe(30);
    expect(s.kcal).toBe(16);
    expect(s.records[0]).toMatchObject({ name: 'Back squat', previous: 75 });
  });

  it('keeps the session in storage for the same day only', () => {
    const store = new Map<string, string>();
    const fake = {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
      removeItem: (k: string) => void store.delete(k),
    } as unknown as Storage;
    const w = startWorkout(session([exercise()]), '2026-12-18');
    saveLocal(w, fake);
    expect(loadLocal('2026-12-18', 1, fake)?.name).toBe('Full body A');
    expect(loadLocal('2026-12-19', 1, fake)).toBeNull();
    expect(loadLocal('2026-12-18', 2, fake)).toBeNull();
    saveLocal(null, fake);
    expect(loadLocal('2026-12-18', 1, fake)).toBeNull();
  });
});
