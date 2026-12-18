import type { PlannedExercise, PlannedSession, WorkoutSetIn } from './types';

/**
 * Live workout mode: one set at a time, a rest timer, and the next set's load adjusted from how the last one felt.
 *
 * The in-session adjustment is the same rule the trainer prescribes with between sessions (backend
 * app/training/strength.py, `autoregulate`): about 2.5% per rep of reserve away from the target, rounded to the
 * exercise's load step. A Kalman filter did better in simulation but failed the robustness check when people
 * misjudge their reps in reserve, so it only draws the strength chart. Within a session the load never moves more
 * than 10% from the prescription.
 *
 * State lives in localStorage, so a reload, a phone call or a dead battery doesn't lose the session; it is
 * dropped the next day. Saving is per exercise and idempotent (PUT replaces that exercise's sets for the day),
 * so an exercise that failed to save offline is simply sent again.
 */

export const RIR_STEP = 0.025;
export const MAX_SESSION_CHANGE = 0.1;
const STORE_KEY = 'smarty.workout';

export interface LiveSet extends WorkoutSetIn {
  done: boolean;
}

export interface LiveExercise {
  key: string;
  name: string;
  cue: string;
  loaded: boolean;
  increment: number;
  restS: number;
  targetReps: number;
  targetRir: number;
  repsLow: number;
  repsHigh: number;
  prescribedKg: number | null;
  kcalPerSet: number | null;
  previousE1rm: number | null;
  sets: LiveSet[];
  /** Why the next set's load changed, shown under it. */
  note: string | null;
  save: 'idle' | 'saving' | 'saved' | 'pending';
}

export interface LiveWorkout {
  date: string;
  day: number;
  name: string;
  startedAt: number;
  finishedAt: number | null;
  exercises: LiveExercise[];
  /** Exercise and set the person is on. */
  ex: number;
  set: number;
  /** Epoch ms the current rest ends, or null when not resting. */
  restUntil: number | null;
}

export function epley(weight: number, repsToFailure: number): number {
  return weight * (1 + repsToFailure / 30);
}

export function roundTo(value: number, increment: number): number {
  if (increment <= 0) return Math.round(value * 10) / 10;
  return Math.max(increment, Math.round(value / increment) * increment);
}

/** The load for the next set, from the set just done (the shipped RIR rule), kept within 10% of the plan. */
export function nextLoad(x: LiveExercise, weight: number, rir: number): number {
  const raw = weight * (1 + RIR_STEP * (rir - x.targetRir));
  let next = roundTo(raw, x.increment);
  if (x.prescribedKg) {
    const lo = x.prescribedKg * (1 - MAX_SESSION_CHANGE);
    const hi = x.prescribedKg * (1 + MAX_SESSION_CHANGE);
    next = Math.min(Math.max(next, roundTo(lo, x.increment)), roundTo(hi, x.increment));
  }
  return next;
}

export function startWorkout(session: PlannedSession, date: string, now = Date.now()): LiveWorkout {
  const exercises = session.exercises.map((x: PlannedExercise): LiveExercise => {
    const logged = x.logged_today?.date === date ? x.logged_today.sets : null;
    const weight = x.loaded ? x.prescription.weight_kg : null;
    return {
      key: x.key,
      name: x.name,
      cue: x.cue,
      loaded: x.loaded,
      increment: x.increment_kg ?? 2.5,
      restS: x.rest_s,
      targetReps: x.prescription.reps,
      targetRir: x.prescription.rir,
      repsLow: x.reps_low,
      repsHigh: x.reps_high,
      prescribedKg: weight,
      kcalPerSet: x.kcal_per_set ?? null,
      previousE1rm: x.e1rm?.e1rm ?? null,
      sets: logged
        ? logged.map((s) => ({ ...s, done: true }))
        : Array.from({ length: x.sets }, () => ({
            weight_kg: weight,
            reps: x.prescription.reps,
            rir: x.prescription.rir,
            done: false,
          })),
      note: null,
      save: logged ? 'saved' : 'idle',
    };
  });
  const first = firstOpen(exercises);
  return {
    date,
    day: session.day,
    name: session.name,
    startedAt: now,
    finishedAt: null,
    exercises,
    ex: first?.ex ?? 0,
    set: first?.set ?? 0,
    restUntil: null,
  };
}

function firstOpen(exercises: LiveExercise[], fromEx = 0): { ex: number; set: number } | null {
  for (let e = fromEx; e < exercises.length; e++) {
    const s = exercises[e].sets.findIndex((x) => !x.done);
    if (s >= 0) return { ex: e, set: s };
  }
  for (let e = 0; e < fromEx; e++) {
    const s = exercises[e].sets.findIndex((x) => !x.done);
    if (s >= 0) return { ex: e, set: s };
  }
  return null;
}

/** Edit the current (not yet done) set. */
export function editSet(w: LiveWorkout, change: Partial<WorkoutSetIn>): LiveWorkout {
  return mapSet(w, w.ex, w.set, (s) => ({ ...s, ...change }));
}

function mapSet(w: LiveWorkout, ex: number, set: number, f: (s: LiveSet) => LiveSet): LiveWorkout {
  return {
    ...w,
    exercises: w.exercises.map((x, i) => (i === ex ? { ...x, sets: x.sets.map((s, j) => (j === set ? f(s) : s)) } : x)),
  };
}

/**
 * Mark the current set done: adjust the rest of this exercise's sets from it, start the rest timer (none after
 * an exercise's last set), and move on. Returns the index of the exercise that was just completed, if any, so the
 * caller can save it.
 */
export function completeSet(
  w: LiveWorkout,
  now = Date.now(),
): { workout: LiveWorkout; finishedExercise: number | null } {
  const x = w.exercises[w.ex];
  const current = x.sets[w.set];
  let sets = x.sets.map((s, j) => (j === w.set ? { ...current, done: true } : s));
  let note: string | null = null;
  if (x.loaded && current.weight_kg && current.reps > 0) {
    const next = nextLoad(x, current.weight_kg, current.rir);
    if (next !== current.weight_kg) {
      const harder = current.rir < x.targetRir;
      note = `${harder ? 'Harder' : 'Easier'} than planned (${current.rir} in reserve, aiming for ${x.targetRir}): next set ${next} kg.`;
    }
    sets = sets.map((s) => (s.done ? s : { ...s, weight_kg: next }));
  } else if (!x.loaded && current.reps > 0 && current.rir > x.targetRir + 1) {
    const reps = Math.min(current.reps + 1, x.repsHigh + 2);
    note = `That felt easy: try ${reps} reps next.`;
    sets = sets.map((s) => (s.done ? s : { ...s, reps }));
  }
  // A new set on an exercise saved earlier (resumed after Finish, or logged earlier today) must be saved again.
  const updated: LiveExercise = { ...x, sets, note, save: 'idle' };
  const exercises = w.exercises.map((e, i) => (i === w.ex ? updated : e));
  const exerciseDone = sets.every((s) => s.done);
  const next = firstOpen(exercises, exerciseDone ? w.ex + 1 : w.ex);
  const workout: LiveWorkout = {
    ...w,
    exercises,
    ex: next?.ex ?? w.ex,
    set: next?.set ?? w.set,
    restUntil: next && !exerciseDone ? now + x.restS * 1000 : next ? now + Math.min(x.restS, 120) * 1000 : null,
    finishedAt: next ? null : now,
  };
  return { workout, finishedExercise: exerciseDone ? w.ex : null };
}

export function skipRest(w: LiveWorkout): LiveWorkout {
  return { ...w, restUntil: null };
}

/** Jump to an exercise (e.g. the rack is busy); its first open set becomes current. */
export function goToExercise(w: LiveWorkout, ex: number): LiveWorkout {
  const s = w.exercises[ex]?.sets.findIndex((x) => !x.done) ?? -1;
  return s < 0 ? w : { ...w, ex, set: s, restUntil: null };
}

/** Add one more set to the current exercise, copying the last one. */
export function addSet(w: LiveWorkout, ex = w.ex): LiveWorkout {
  const x = w.exercises[ex];
  const last = x.sets[x.sets.length - 1];
  const sets = [...x.sets, { weight_kg: last.weight_kg, reps: last.reps, rir: last.rir, done: false }];
  const exercises = w.exercises.map((e, i) => (i === ex ? { ...e, sets, save: 'idle' as const } : e));
  return { ...w, exercises, ex, set: sets.length - 1, finishedAt: null };
}

export function finishNow(w: LiveWorkout, now = Date.now()): LiveWorkout {
  return { ...w, finishedAt: now, restUntil: null };
}

export function setSave(w: LiveWorkout, ex: number, save: LiveExercise['save']): LiveWorkout {
  return { ...w, exercises: w.exercises.map((e, i) => (i === ex ? { ...e, save } : e)) };
}

/** Sets to send for an exercise: the done ones, without the bookkeeping. */
export function setsToSave(x: LiveExercise): WorkoutSetIn[] {
  return x.sets.filter((s) => s.done && s.reps > 0).map(({ weight_kg, reps, rir }) => ({ weight_kg, reps, rir }));
}

export interface Summary {
  minutes: number;
  sets: number;
  volumeKg: number;
  kcal: number;
  /** Exercises whose best set today beats the previous estimated one-rep max. */
  records: { name: string; e1rm: number; previous: number }[];
  unsaved: number;
}

export function summarise(w: LiveWorkout): Summary {
  let sets = 0;
  let volume = 0;
  let kcal = 0;
  const records: Summary['records'] = [];
  for (const x of w.exercises) {
    const done = x.sets.filter((s) => s.done && s.reps > 0);
    sets += done.length;
    kcal += done.length * (x.kcalPerSet ?? 0);
    let best = 0;
    for (const s of done) {
      if (s.weight_kg) {
        volume += s.weight_kg * s.reps;
        best = Math.max(best, epley(s.weight_kg, s.reps + s.rir));
      }
    }
    if (x.previousE1rm && best > x.previousE1rm * 1.005) {
      records.push({ name: x.name, e1rm: Math.round(best * 10) / 10, previous: x.previousE1rm });
    }
  }
  const end = w.finishedAt ?? Date.now();
  return {
    minutes: Math.max(1, Math.round((end - w.startedAt) / 60000)),
    sets,
    volumeKg: Math.round(volume),
    kcal: Math.round(kcal),
    records,
    unsaved: w.exercises.filter((x) => x.save === 'pending' && setsToSave(x).length).length,
  };
}

export function saveLocal(w: LiveWorkout | null, store: Storage = localStorage): void {
  try {
    if (w) store.setItem(STORE_KEY, JSON.stringify(w));
    else store.removeItem(STORE_KEY);
  } catch {
    // Private mode or a full disk: the session still works, it just won't survive a reload.
  }
}

/** The saved session for ``date`` and ``day``, if there is one. */
export function loadLocal(date: string, day?: number, store: Storage = localStorage): LiveWorkout | null {
  try {
    const raw = store.getItem(STORE_KEY);
    if (!raw) return null;
    const w = JSON.parse(raw) as LiveWorkout;
    if (w.date !== date || (day !== undefined && w.day !== day)) return null;
    return w;
  } catch {
    return null;
  }
}
