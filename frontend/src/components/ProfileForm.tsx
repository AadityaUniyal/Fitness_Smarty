import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { messageOf } from '@/lib/api';
import { birthYearError } from '@/lib/age';
import { ACTIVITY_LABELS } from '@/lib/format';
import type { Activity, GoalKind, ProfileIn, Sex, User } from '@/lib/types';
import { Button, Field, InlineError, Input, Segmented, Select } from './ui';

export const RATES: Record<GoalKind, { value: number; label: string }[]> = {
  lose: [
    { value: 0.25, label: '0.25 kg a week (gentle)' },
    { value: 0.5, label: '0.5 kg a week (steady)' },
    { value: 0.75, label: '0.75 kg a week (fast)' },
    { value: 1, label: '1 kg a week (very fast)' },
  ],
  maintain: [{ value: 0, label: 'Keep my weight' }],
  gain: [
    { value: 0.1, label: '0.1 kg a week (lean)' },
    { value: 0.25, label: '0.25 kg a week (steady)' },
    { value: 0.5, label: '0.5 kg a week (fast)' },
  ],
};

export const DEFAULT_RATE: Record<GoalKind, number> = { lose: 0.5, maintain: 0, gain: 0.25 };

/** The most a pace picked here may be; the server refuses more. A roadmap caps loss at 1% of body weight. */
const MAX_RATE = 1;

/**
 * The listed paces, plus the person's own when it isn't one of them (set before these options, or by a roadmap
 * they had), so the box shows the pace that will be saved.
 */
export function rateOptions(goal: GoalKind, own: number | null) {
  const listed = RATES[goal];
  if (goal === 'maintain' || own === null || !(own > 0 && own <= MAX_RATE) || listed.some((r) => r.value === own)) {
    return listed;
  }
  return [...listed, { value: own, label: `${own} kg a week (your current pace)` }].sort((a, b) => a.value - b.value);
}

/** This week's pace from the person's roadmap, which sets it in place of the goal fields. */
export interface RoadmapPace {
  look: string;
  phase: string;
  /** Negative while losing. */
  rateKgPerWeek: number;
}

function describePace({ phase, rateKgPerWeek: r }: RoadmapPace): string {
  const pace =
    Math.abs(r) < 0.005
      ? 'Holding your weight'
      : `${r > 0 ? 'Gaining' : 'Losing'} about ${Math.abs(r).toFixed(2)} kg a week`;
  return `${pace} this week (${phase}).`;
}

interface Props {
  user: User;
  currentWeight: number | null;
  /** Shown under the weight field, e.g. the last weigh-in when it wasn't today. */
  weightHint?: string;
  submitLabel: string;
  onSave: (profile: ProfileIn) => Promise<void>;
  /** With a roadmap the pace comes from it: the goal fields are replaced by a note and not sent. */
  roadmap?: RoadmapPace | null;
}

export function ProfileForm({ user, currentWeight, weightHint, submitLabel, onSave, roadmap = null }: Props) {
  const [name, setName] = useState(user.name);
  const [sex, setSex] = useState<Sex>(user.sex ?? 'female');
  const [birthYear, setBirthYear] = useState(user.birth_year ? String(user.birth_year) : '');
  const [height, setHeight] = useState(user.height_cm ? String(user.height_cm) : '');
  const [weight, setWeight] = useState(currentWeight ? String(currentWeight) : '');
  const [activity, setActivity] = useState<Activity>(user.activity ?? 'light');
  const [goal, setGoal] = useState<GoalKind>(user.goal_kind ?? 'lose');
  const ownRate = user.goal_rate_kg_per_week;
  const [rate, setRate] = useState<number>(() =>
    rateOptions(goal, ownRate).some((r) => r.value === ownRate) ? ownRate! : DEFAULT_RATE[goal],
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  function changeGoal(next: GoalKind) {
    setGoal(next);
    if (!options(next).some((r) => r.value === rate)) setRate(DEFAULT_RATE[next]);
  }

  const options = (kind: GoalKind) => rateOptions(kind, user.goal_kind === kind ? ownRate : null);

  function validate(): Record<string, string> {
    const e: Record<string, string> = {};
    const by = Number(birthYear);
    const h = Number(height);
    const w = Number(weight);
    if (!name.trim()) e.name = 'Enter your name.';
    const yearError = birthYearError(by);
    if (yearError) e.birthYear = yearError;
    if (!(h >= 120 && h <= 230)) e.height = 'Enter your height in centimetres (120 to 230).';
    if (!(w >= 30 && w <= 300)) e.weight = 'Enter your weight in kilograms (30 to 300).';
    return e;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = validate();
    setErrors(found);
    setSaved(false);
    if (Object.keys(found).length) return;
    setBusy(true);
    setFormError(null);
    try {
      await onSave({
        name: name.trim(),
        sex,
        birth_year: Number(birthYear),
        height_cm: Number(height),
        weight_kg: Number(weight),
        activity,
        ...(roadmap ? {} : { goal_kind: goal, goal_rate_kg_per_week: goal === 'maintain' ? 0 : rate }),
      });
      setSaved(true);
    } catch (err) {
      setFormError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5" noValidate>
      <Field label="Name" htmlFor="pf-name" error={errors.name}>
        <Input id="pf-name" value={name} maxLength={100} onChange={(e) => setName(e.target.value)} />
      </Field>

      <div className="space-y-1.5">
        <p className="text-sm font-bold">Sex</p>
        <Segmented
          label="Sex"
          value={sex}
          onChange={setSex}
          options={[
            { value: 'female', label: 'Female' },
            { value: 'male', label: 'Male' },
          ]}
        />
        <p className="text-sm text-muted">
          Used by the calorie formula for your starting estimate, and to open Sakhi, the section for adult women.
        </p>
      </div>

      <div className="grid gap-5 sm:grid-cols-3">
        <Field label="Birth year" htmlFor="pf-year" error={errors.birthYear}>
          <Input
            id="pf-year"
            inputMode="numeric"
            placeholder="1998"
            value={birthYear}
            onChange={(e) => setBirthYear(e.target.value)}
          />
        </Field>
        <Field label="Height (cm)" htmlFor="pf-height" error={errors.height}>
          <Input
            id="pf-height"
            inputMode="decimal"
            placeholder="165"
            value={height}
            onChange={(e) => setHeight(e.target.value)}
          />
        </Field>
        <Field label="Weight today (kg)" htmlFor="pf-weight" error={errors.weight} hint={weightHint}>
          <Input
            id="pf-weight"
            inputMode="decimal"
            placeholder="68.5"
            value={weight}
            onChange={(e) => setWeight(e.target.value)}
          />
        </Field>
      </div>

      <Field
        label="How active are you?"
        htmlFor="pf-activity"
        hint="Only for the starting estimate. Your weigh-ins take over after a few weeks."
      >
        <Select id="pf-activity" value={activity} onChange={(e) => setActivity(e.target.value as Activity)}>
          {(Object.keys(ACTIVITY_LABELS) as Activity[]).map((a) => (
            <option key={a} value={a}>
              {ACTIVITY_LABELS[a]}
            </option>
          ))}
        </Select>
      </Field>

      {roadmap ? (
        <div className="space-y-1.5">
          <p className="text-sm font-bold">Goal</p>
          <p className="text-[15px]">{describePace(roadmap)}</p>
          <p className="text-sm text-muted">
            Your {roadmap.look.toLowerCase()} roadmap sets the pace each week.{' '}
            <Link to="/goal" className="font-bold text-fg underline underline-offset-2">
              Change the look
            </Link>
          </p>
        </div>
      ) : (
        <>
          <div className="space-y-1.5">
            <p className="text-sm font-bold">Goal</p>
            <Segmented
              label="Goal"
              value={goal}
              onChange={changeGoal}
              options={[
                { value: 'lose', label: 'Lose weight' },
                { value: 'maintain', label: 'Maintain' },
                { value: 'gain', label: 'Gain weight' },
              ]}
            />
          </div>

          {goal !== 'maintain' && (
            <Field
              label="How fast?"
              htmlFor="pf-rate"
              hint={
                goal === 'lose'
                  ? 'For safety we never plan more than 1% of your body weight a week, or a deficit over 25% of what you burn.'
                  : 'Slower gain means less of it is fat.'
              }
            >
              <Select id="pf-rate" value={rate} onChange={(e) => setRate(Number(e.target.value))}>
                {options(goal).map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </Select>
            </Field>
          )}
        </>
      )}

      <InlineError message={formError} />
      <div className="flex items-center gap-3">
        <Button type="submit" loading={busy}>
          {submitLabel}
        </Button>
        {saved && (
          <p
            role="status"
            className="animate-pop-in rounded-full border border-line bg-lime px-3 py-0.5 text-sm font-bold text-night"
          >
            Saved
          </p>
        )}
      </div>
    </form>
  );
}
