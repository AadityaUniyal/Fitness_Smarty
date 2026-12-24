import { Check, ChevronLeft, Minus, Plus, Timer, Trophy } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Badge, Button, ButtonLink, Card, cx, ErrorState, PageSkeleton } from '@/components/ui';
import { api } from '@/lib/api';
import { localToday } from '@/lib/dates';
import { setsQueue } from '@/lib/setsQueue';
import type { TrainingProgram } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import {
  addSet,
  completeSet,
  editSet,
  finishNow,
  goToExercise,
  type LiveWorkout,
  loadLocal,
  saveLocal,
  setSave,
  setsToSave,
  skipRest,
  startWorkout,
  summarise,
} from '@/lib/workout';

/** Keep the screen on while the workout is open (Screen Wake Lock API, where the browser has it). */
function useWakeLock(active: boolean) {
  useEffect(() => {
    if (!active || !('wakeLock' in navigator)) return;
    let lock: WakeLockSentinel | null = null;
    let live = true;
    const acquire = () =>
      navigator.wakeLock.request('screen').then(
        (l) => {
          if (live) lock = l;
          else void l.release();
        },
        () => undefined, // low battery or not allowed: the workout still works
      );
    const onVisible = () => document.visibilityState === 'visible' && void acquire();
    void acquire();
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      live = false;
      document.removeEventListener('visibilitychange', onVisible);
      void lock?.release();
    };
  }, [active]);
}

/** Re-render every quarter second while ``on``, for the rest countdown. */
function useNow(on: boolean): number {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!on) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [on]);
  return now;
}

function pickSession(p: TrainingProgram, day: number | null) {
  const wanted = day ?? p.today_day ?? p.next_day;
  return p.sessions.find((s) => s.day === wanted) ?? p.sessions[0];
}

export function WorkoutPage() {
  const [params] = useSearchParams();
  const dayParam = params.get('day');
  const program = useAsync(api.program);
  if (!program.data)
    return program.error ? <ErrorState message={program.error} onRetry={program.reload} /> : <PageSkeleton />;
  const session = pickSession(program.data, dayParam ? Number(dayParam) : null);
  if (!session) return <ErrorState message="No session to start. Set up your training first." />;
  return (
    <Live key={session.day} initial={loadLocal(localToday(), session.day) ?? startWorkout(session, localToday())} />
  );
}

function Live({ initial }: { initial: LiveWorkout }) {
  const navigate = useNavigate();
  const [w, setW] = useState(initial);
  const latest = useRef(w);
  latest.current = w;
  const resting = w.restUntil !== null && !w.finishedAt;
  const now = useNow(resting);
  useWakeLock(!w.finishedAt);

  useEffect(() => saveLocal(w), [w]);

  const save = useCallback(async (ex: number) => {
    const x = latest.current.exercises[ex];
    const sets = setsToSave(x);
    if (!sets.length) return;
    setW((cur) => setSave(cur, ex, 'saving'));
    try {
      // Kept on the device first; the save carries the workout's own day, so a late send still lands on it.
      const body = {
        performed_on: latest.current.date,
        exercise_key: x.key,
        sets,
        recorded_at: new Date().toISOString(),
      };
      const result = await setsQueue.submit(body);
      // A set finished while this was sending is not in it: leave the exercise to be saved again.
      setW((cur) =>
        setsToSave(cur.exercises[ex]).length === sets.length
          ? setSave(cur, ex, result === 'queued' ? 'pending' : 'saved')
          : cur,
      );
    } catch {
      setW((cur) => setSave(cur, ex, 'idle')); // the server refused these sets; they can be corrected and saved again
    }
  }, []);

  // The queue sends waiting saves when the connection comes back; tick them off as they leave it.
  useEffect(
    () =>
      setsQueue.onChange((pending) => {
        const waiting = new Set(
          pending.filter((p) => p.body.performed_on === latest.current.date).map((p) => p.body.exercise_key),
        );
        setW((cur) => ({
          ...cur,
          exercises: cur.exercises.map((e) =>
            e.save === 'pending' && !waiting.has(e.key) ? { ...e, save: 'saved' } : e,
          ),
        }));
      }),
    [],
  );

  // Rest over: buzz once and clear the timer.
  useEffect(() => {
    if (resting && w.restUntil !== null && now >= w.restUntil) {
      navigator.vibrate?.([200, 100, 200]);
      setW((cur) => skipRest(cur));
    }
  }, [now, resting, w.restUntil]);

  function done() {
    const r = completeSet(w);
    setW(r.workout);
    if (r.finishedExercise !== null) void save(r.finishedExercise);
  }

  function finish() {
    const finished = finishNow(w);
    setW(finished);
    finished.exercises.forEach((x, i) => {
      if (x.save !== 'saved' && setsToSave(x).length) void save(i);
    });
  }

  if (w.finishedAt) {
    return (
      <SummaryView
        w={w}
        onRetry={() => void setsQueue.flush()}
        onClose={() => {
          saveLocal(null);
          navigate('/train');
        }}
        onResume={() => setW({ ...w, finishedAt: null })}
      />
    );
  }

  const x = w.exercises[w.ex];
  const s = x.sets[w.set];
  const left = resting && w.restUntil ? Math.max(0, Math.ceil((w.restUntil - now) / 1000)) : 0;
  const doneSets = w.exercises.reduce((n, e) => n + e.sets.filter((z) => z.done).length, 0);
  const allSets = w.exercises.reduce((n, e) => n + e.sets.length, 0);

  return (
    <div className="mx-auto max-w-xl space-y-5 pb-10">
      <header className="flex items-center gap-3 pt-2">
        <Link to="/train" aria-label="Back to the plan" className="press rounded-full border border-line p-2">
          <ChevronLeft className="size-5" aria-hidden />
        </Link>
        <div className="flex-1">
          <p className="text-xs font-bold tracking-[0.2em] text-lime uppercase">Live workout</p>
          <h1 className="font-display text-4xl">{w.name}</h1>
        </div>
        <Badge tone="sun">
          {doneSets}/{allSets} sets
        </Badge>
      </header>

      {resting ? (
        <Card tone="blue">
          <div className="text-center" role="timer" aria-live="off">
            <p className="flex items-center justify-center gap-2 text-sm font-bold tracking-[0.14em] uppercase">
              <Timer className="size-4" aria-hidden /> Rest
            </p>
            <p className="font-display my-2 text-7xl tabular-nums">
              {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}
            </p>
            <p className="text-[15px]">
              Next: <strong>{x.name}</strong>, set {w.set + 1} of {x.sets.length}
              {x.loaded && s.weight_kg ? ` at ${s.weight_kg} kg` : ''}
            </p>
            {x.note && <p className="mt-2 text-sm">{x.note}</p>}
            <div className="mt-4 flex justify-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setW({ ...w, restUntil: (w.restUntil ?? 0) + 30_000 })}
              >
                +30 s
              </Button>
              <Button size="sm" onClick={() => setW(skipRest(w))}>
                Skip rest
              </Button>
            </div>
          </div>
        </Card>
      ) : (
        <Card>
          <p className="text-xs font-bold tracking-[0.14em] text-muted uppercase">
            Exercise {w.ex + 1} of {w.exercises.length} · set {w.set + 1} of {x.sets.length}
          </p>
          <h2 className="mt-1 text-3xl font-extrabold">{x.name}</h2>
          <p className="mt-1 text-sm text-muted">
            {x.repsLow}-{x.repsHigh} reps, stop with {x.targetRir} in reserve. {x.cue}
          </p>
          {x.note && (
            <p role="status" className="mt-3 rounded-xl border border-line bg-surface px-3 py-2 text-sm">
              {x.note}
            </p>
          )}
          <div className="mt-5 space-y-4">
            {x.loaded && (
              <Stepper
                label="Weight"
                unit="kg"
                value={s.weight_kg ?? 0}
                step={x.increment || 1}
                min={0}
                onChange={(v) => setW(editSet(w, { weight_kg: v || null }))}
              />
            )}
            <Stepper label="Reps" value={s.reps} step={1} min={0} onChange={(v) => setW(editSet(w, { reps: v }))} />
            <div>
              <p className="mb-2 text-sm font-bold">Reps left in the tank</p>
              <div role="radiogroup" aria-label="Reps left in the tank" className="grid grid-cols-6 gap-2">
                {[0, 1, 2, 3, 4, 5].map((r) => (
                  <button
                    key={r}
                    type="button"
                    role="radio"
                    aria-checked={s.rir === r}
                    onClick={() => setW(editSet(w, { rir: r }))}
                    className={cx(
                      'press rounded-xl border py-2 text-lg font-extrabold tabular-nums',
                      s.rir === r ? 'border-lime bg-lime text-night' : 'border-line bg-surface',
                    )}
                  >
                    {r === 5 ? '5+' : r}
                  </button>
                ))}
              </div>
            </div>
          </div>
          <Button size="lg" className="mt-6 w-full" onClick={done} disabled={x.loaded && !s.weight_kg}>
            <Check className="size-5" aria-hidden /> Done set
          </Button>
          {x.loaded && !s.weight_kg && (
            <p className="mt-2 text-center text-sm text-muted">
              Enter the weight you used to log this set. First time? Pick one you could lift {x.repsHigh} times with{' '}
              {x.targetRir} to spare.
            </p>
          )}
        </Card>
      )}

      <Card title="Today's exercises">
        <ol className="space-y-2">
          {w.exercises.map((e, i) => {
            const n = e.sets.filter((z) => z.done).length;
            const complete = n === e.sets.length;
            return (
              <li key={e.key + i}>
                <button
                  type="button"
                  onClick={() => setW(goToExercise(w, i))}
                  disabled={complete}
                  aria-current={i === w.ex ? 'step' : undefined}
                  className={cx(
                    'flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left',
                    i === w.ex ? 'border-lime' : 'border-line',
                    complete && 'opacity-60',
                  )}
                >
                  <span className="font-semibold">{e.name}</span>
                  <span className="flex items-center gap-2 text-sm tabular-nums">
                    {e.save === 'pending' && <Badge tone="sun">waiting to sync</Badge>}
                    {e.save === 'saved' && <Check className="size-4 text-lime" aria-label="saved" />}
                    {n}/{e.sets.length}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => setW(addSet(w))}>
            <Plus className="size-4" aria-hidden /> One more set
          </Button>
          <Button variant="ghost" size="sm" onClick={finish}>
            Finish workout
          </Button>
        </div>
      </Card>
    </div>
  );
}

function Stepper({
  label,
  unit,
  value,
  step,
  min,
  onChange,
}: {
  label: string;
  unit?: string;
  value: number;
  step: number;
  min: number;
  onChange: (v: number) => void;
}) {
  const fix = (v: number) => Math.max(min, Math.round(v * 100) / 100);
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-sm font-bold">{label}</span>
      <div className="flex items-center gap-2">
        <button
          type="button"
          aria-label={`Less ${label.toLowerCase()}`}
          onClick={() => onChange(fix(value - step))}
          className="press rounded-full border border-line p-3"
        >
          <Minus className="size-5" aria-hidden />
        </button>
        <input
          aria-label={label}
          inputMode="decimal"
          value={value}
          onChange={(e) => {
            const v = Number(e.target.value.replace(',', '.'));
            if (Number.isFinite(v)) onChange(fix(v));
          }}
          className="w-24 rounded-xl border border-line bg-surface py-2 text-center text-2xl font-extrabold tabular-nums"
        />
        {unit && <span className="w-6 text-sm text-muted">{unit}</span>}
        <button
          type="button"
          aria-label={`More ${label.toLowerCase()}`}
          onClick={() => onChange(fix(value + step))}
          className="press rounded-full border border-line p-3"
        >
          <Plus className="size-5" aria-hidden />
        </button>
      </div>
    </div>
  );
}

function SummaryView({
  w,
  onRetry,
  onClose,
  onResume,
}: {
  w: LiveWorkout;
  onRetry: () => void;
  onClose: () => void;
  onResume: () => void;
}) {
  const s = summarise(w);
  const saving = w.exercises.some((x) => x.save === 'saving');
  return (
    <div className="mx-auto max-w-xl space-y-5 pb-10">
      <header className="pt-2">
        <p className="text-xs font-bold tracking-[0.2em] text-lime uppercase">Workout done</p>
        <h1 className="font-display text-5xl">{w.name}</h1>
      </header>
      <Card tone="lime">
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {[
            ['Minutes', s.minutes],
            ['Sets', s.sets],
            ['Volume', `${s.volumeKg.toLocaleString('en-IN')} kg`],
            ['About', `${s.kcal} kcal`],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-xs font-bold tracking-wide uppercase opacity-80">{k}</dt>
              <dd className="text-2xl font-extrabold tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-sm text-night/75">
          Calories are a rough estimate for interest and are not added to your food target.
        </p>
      </Card>
      {s.records.length > 0 && (
        <Card title="New bests" tone="sun">
          <ul className="space-y-1">
            {s.records.map((r) => (
              <li key={r.name} className="flex items-center gap-2 text-[15px]">
                <Trophy className="size-4" aria-hidden />
                <strong>{r.name}</strong>: estimated one-rep max {r.e1rm} kg (was {r.previous} kg)
              </li>
            ))}
          </ul>
        </Card>
      )}
      {s.unsaved > 0 && (
        <Card title="Waiting to sync" tone="sun">
          <p className="text-[15px]">
            {s.unsaved} exercise{s.unsaved === 1 ? '' : 's'} couldn’t reach the server yet, probably because you are
            offline. They are safe on this phone and go out by themselves the next time Smarty is open and online.
          </p>
          <Button size="sm" className="mt-3" onClick={onRetry} loading={saving}>
            Try again now
          </Button>
        </Card>
      )}
      <div className="flex flex-wrap gap-3">
        <Button size="lg" onClick={onClose} disabled={saving}>
          Done
        </Button>
        <Button variant="secondary" size="lg" onClick={onResume}>
          Back to the workout
        </Button>
        <ButtonLink to="/progress?tab=progress" variant="ghost" size="lg">
          See progress
        </ButtonLink>
      </div>
    </div>
  );
}
