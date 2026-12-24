import { Baby, CalendarCheck, Flower2, Sun } from 'lucide-react';
import { type FormEvent, type ReactNode, useState } from 'react';
import { Link } from 'react-router-dom';
import { cx } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { addDays, formatLong, localToday } from '@/lib/dates';
import type { HerLifeStage, LifeStageKind } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import { pillClass, SakhiError, SakhiLoading, SakhiTitle, SoftCard } from './parts';

const inputClass =
  'w-full rounded-2xl border border-plum/15 bg-white px-4 py-2.5 text-[15px] outline-none focus:border-rose focus:ring-2 focus:ring-rose/20';

type Choice = 'none' | LifeStageKind;

const BIRTH: LifeStageKind[] = ['breastfeeding', 'postpartum'];
const DATED: LifeStageKind[] = ['pregnant', ...BIRTH];

export function MotherPage() {
  const status = useAsync(api.herStatus);
  const [saved, setSaved] = useState<HerLifeStage | null | undefined>(undefined);
  const stage = saved !== undefined ? saved : (status.data?.life_stage ?? null);

  return (
    <div>
      <SakhiTitle
        title="Life stage"
        mood="calm"
        subtitle="Pregnancy, the year after birth, perimenopause and after menopause. Tell Sakhi where you are and Smarty adjusts what it needs to: eating targets in pregnancy and breastfeeding, training after birth, and the Cycle page around menopause."
      />
      {status.loading && !status.data ? (
        <SakhiLoading />
      ) : status.error && !status.data ? (
        <SakhiError message={status.error} onRetry={status.reload} />
      ) : (
        <div className="space-y-6">
          {stage && <Current stage={stage} />}
          {stage?.active && stage.on && BIRTH.includes(stage.kind) && <Cleared stage={stage} onSaved={setSaved} />}
          <StageForm stage={stage} onSaved={setSaved} />
          <Sources />
        </div>
      )}
    </div>
  );
}

function Current({ stage }: { stage: HerLifeStage }) {
  const heading =
    stage.kind === 'pregnant'
      ? `Due ${formatLong(stage.on!)}`
      : BIRTH.includes(stage.kind)
        ? `Baby born ${formatLong(stage.on!)}`
        : 'Your stage';
  return (
    <SoftCard tone={stage.active ? 'petal' : 'marigold'}>
      <p className="text-sm font-semibold text-plum-soft">{heading}</p>
      <p className="sakhi-display mt-1 text-3xl font-semibold">{stage.label}</p>
      {!stage.active ? (
        <p className="mt-2 font-medium">{stage.note}</p>
      ) : stage.energy_kcal > 0 ? (
        <>
          <div className="mt-4 flex flex-wrap gap-4">
            <Stat value={`+${stage.energy_kcal}`} unit="kcal a day" />
            <Stat value={stage.protein_g ? `+${stage.protein_g}` : '+0'} unit="g protein a day" />
          </div>
          <p className="mt-4 text-sm leading-relaxed text-plum-soft">
            Your{' '}
            <Link to="/progress?tab=week" className="font-semibold text-rose underline">
              coach target
            </Link>{' '}
            now adds these to your formula estimate. Weight forecasts are switched off, because weight changes now
            aren't a simple calorie balance.
            {stage.kind === 'pregnant' &&
              stage.trimester === 1 &&
              ' ICMR-NIN lists no extra protein for the first trimester.'}
            {stage.kind === 'breastfeeding' && ' Train also eases you back in after the birth.'}
          </p>
        </>
      ) : (
        <p className="mt-3 text-sm leading-relaxed text-plum-soft">{WHAT_CHANGES[stage.kind]}</p>
      )}
    </SoftCard>
  );
}

const WHAT_CHANGES: Partial<Record<LifeStageKind, ReactNode>> = {
  postpartum: (
    <>
      Your eating targets stay as they were: ICMR-NIN adds energy only while breastfeeding.{' '}
      <Link to="/train" className="font-semibold text-rose underline">
        Train
      </Link>{' '}
      eases you back in: more reps in reserve and a set fewer until your postnatal check and for 6 weeks after, and
      lifts you last did before the birth restart at about 70% of that weight.
    </>
  ),
  perimenopause: (
    <>
      Changes to your periods are often one of the first signs, so the{' '}
      <Link to="/her/cycle" className="font-semibold text-rose underline">
        Cycle
      </Link>{' '}
      page treats predictions as rough and swaps its usual-range notes for perimenopause ones. Check-ins can log hot
      flushes and night sweats. Your eating targets don't change.
    </>
  ),
  postmenopause: (
    <>
      Period predictions and cycle patterns are switched off. If you log any bleeding, Sakhi will remind you that
      bleeding after menopause should always be checked by a doctor, even if it's only a little or only once. Train
      shows why strength work matters for your bones now. Your eating targets don't change.
    </>
  ),
};

function Stat({ value, unit }: { value: string; unit: string }) {
  return (
    <div className="rounded-2xl bg-white/70 px-5 py-3">
      <p className="text-3xl font-bold">{value}</p>
      <p className="text-sm text-plum-soft">{unit}</p>
    </div>
  );
}

/** After birth: the day a doctor or midwife said exercise is fine. Training eases for 6 weeks from it. */
function Cleared({ stage, onSaved }: { stage: HerLifeStage; onSaved: (s: HerLifeStage | null) => void }) {
  const today = localToday();
  const [on, setOn] = useState(today);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const save = async (value: string | null) => {
    setBusy(true);
    setMessage(null);
    try {
      const out = await api.setCleared(value);
      onSaved(out.life_stage);
      setMessage(value ? 'Saved. Train now counts your 6 weeks of easing in from this day.' : 'Cleared date removed.');
    } catch (err) {
      setMessage(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SoftCard tone="sage">
      <h2 className="sakhi-display flex items-center gap-2 text-2xl font-semibold">
        <CalendarCheck className="size-5 text-rose" aria-hidden /> Your postnatal check
      </h2>
      {stage.cleared_on ? (
        <>
          <p className="mt-3 leading-relaxed">
            Cleared for exercise on <strong>{formatLong(stage.cleared_on)}</strong>. Train eases you in for 6 weeks from
            then, and running waits until at least 12 weeks after the birth.
          </p>
          <button type="button" className={pillClass('quiet', 'mt-4')} disabled={busy} onClick={() => save(null)}>
            Undo
          </button>
        </>
      ) : (
        <>
          <p className="mt-3 text-sm leading-relaxed text-plum-soft">
            Gentle walking, stretches and pelvic floor exercises can start as soon as you feel up to it after a
            straightforward birth. Before anything high-impact, get advice at your postnatal check (usually around 6
            weeks). After a caesarean or a complicated birth, recovery takes longer: ask your doctor or midwife before
            anything strenuous. Once they say exercise is fine, tell Sakhi.
          </p>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <label className="block">
              <span className="text-sm font-semibold">Cleared on</span>
              <input
                type="date"
                className={cx(inputClass, 'mt-1')}
                value={on}
                min={stage.on ?? undefined}
                max={today}
                onChange={(e) => setOn(e.target.value)}
              />
            </label>
            <button type="button" className={pillClass('primary')} disabled={busy || !on} onClick={() => save(on)}>
              {busy ? 'Saving…' : "I've been cleared for exercise"}
            </button>
          </div>
        </>
      )}
      {message && <p className="mt-3 text-sm font-medium">{message}</p>}
    </SoftCard>
  );
}

const OPTIONS: { value: Choice; label: string; hint?: string }[] = [
  { value: 'none', label: 'None of these' },
  { value: 'pregnant', label: "I'm pregnant" },
  { value: 'breastfeeding', label: "I'm breastfeeding" },
  { value: 'postpartum', label: "I've had a baby", hint: 'In the last 12 months, not breastfeeding.' },
  {
    value: 'perimenopause',
    label: 'Perimenopause',
    hint: 'Periods are changing in the years before menopause. Usually between 45 and 55, but it can start earlier.',
  },
  { value: 'postmenopause', label: 'After menopause', hint: 'No period for 12 months or more.' },
];

function StageForm({ stage, onSaved }: { stage: HerLifeStage | null; onSaved: (s: HerLifeStage | null) => void }) {
  const today = localToday();
  const [choice, setChoice] = useState<Choice>(stage?.kind ?? 'none');
  const [on, setOn] = useState(stage?.on ?? '');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const dated = choice !== 'none' && DATED.includes(choice);
  const hint = OPTIONS.find((o) => o.value === choice)?.hint;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const out = await api.setLifeStage(choice === 'none' ? null : choice, dated ? on || null : null);
      onSaved(out.life_stage);
      setMessage('Saved.');
    } catch (err) {
      setMessage(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const icon =
    choice === 'perimenopause' || choice === 'postmenopause' ? (
      <Sun className="size-5 text-rose" aria-hidden />
    ) : choice === 'none' ? (
      <Flower2 className="size-5 text-rose" aria-hidden />
    ) : (
      <Baby className="size-5 text-rose" aria-hidden />
    );

  return (
    <SoftCard>
      <h2 className="sakhi-display flex items-center gap-2 text-2xl font-semibold">{icon} Your stage</h2>
      <form onSubmit={submit} className="mt-4 space-y-4">
        <div role="radiogroup" aria-label="Stage" className="flex flex-wrap gap-2">
          {OPTIONS.map((o) => (
            <button
              key={o.value}
              type="button"
              role="radio"
              aria-checked={choice === o.value}
              onClick={() => setChoice(o.value)}
              className={cx(
                'rounded-full px-4 py-2 text-[15px] font-semibold transition-colors',
                choice === o.value ? 'bg-plum text-blush' : 'bg-white/70 text-plum-soft hover:text-plum',
              )}
            >
              {o.label}
            </button>
          ))}
        </div>
        {hint && <p className="text-sm text-plum-soft">{hint}</p>}
        {dated && (
          <label className="block max-w-xs">
            <span className="text-sm font-semibold">{choice === 'pregnant' ? 'Due date' : "Baby's birth date"}</span>
            <input
              type="date"
              className={cx(inputClass, 'mt-1')}
              value={on}
              min={choice === 'pregnant' ? addDays(today, -21) : addDays(today, -365)}
              max={choice === 'pregnant' ? addDays(today, 294) : today}
              onChange={(e) => setOn(e.target.value)}
            />
          </label>
        )}
        <button type="submit" className={pillClass('primary')} disabled={busy || (dated && !on)}>
          {busy ? 'Saving…' : 'Save'}
        </button>
        {message && <p className="text-sm font-medium">{message}</p>}
      </form>
      <p className="mt-4 text-sm leading-relaxed text-plum-soft">
        This is stored on Smarty's server with your profile (unlike your cycle dates), because your calorie target and
        training plan are worked out there. You can change or clear it at any time, and it is included in your data
        export.
      </p>
    </SoftCard>
  );
}

function Sources() {
  return (
    <SoftCard tone="sage">
      <h2 className="font-semibold">Where this comes from</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-relaxed">
        <li>
          ICMR-NIN, Nutrient Requirements for Indians 2020 (brief note): pregnancy +350 kcal a day; breastfeeding +600
          kcal (0-6 months) and +520 kcal (7-12 months). Protein, added to 0.83 g per kg: +9.5 g (2nd trimester), +22 g
          (3rd trimester), +16.9 g (0-6 months of breastfeeding), +13.2 g (6-12 months). It gives no pregnancy values
          for iron, calcium or folate, and no separate values after menopause.
        </li>
        <li>
          NHS, "Keeping fit and healthy with a baby": gentle exercise as soon as you feel up to it after a
          straightforward birth; advice at the 6-week postnatal check before high-impact exercise; longer recovery after
          a caesarean.
        </li>
        <li>
          Goom, Donnelly and Brockwell (2019), "Returning to running postnatal": wait at least 12 weeks before planning
          a return to running. Smarty's easing (2 more reps in reserve, a set fewer, 70% of pre-birth loads) is its own
          cautious choice, not taken from these sources.
        </li>
        <li>
          NHS pages on menopause and perimenopause, postmenopausal bleeding, and preventing osteoporosis
          (weight-bearing, strengthening and balance exercise).
        </li>
        <li>Sakhi gives information only. Your doctor or midwife's advice comes first.</li>
      </ul>
    </SoftCard>
  );
}
