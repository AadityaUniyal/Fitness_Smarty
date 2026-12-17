import { Baby } from 'lucide-react';
import { type FormEvent, useState } from 'react';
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

export function MotherPage() {
  const status = useAsync(api.herStatus);
  const [saved, setSaved] = useState<HerLifeStage | null | undefined>(undefined);
  const stage = saved !== undefined ? saved : status.data?.life_stage ?? null;

  return (
    <div>
      <SakhiTitle
        title="Pregnancy & baby"
        mood="calm"
        subtitle="Tell Sakhi if you're pregnant or breastfeeding. Your calorie and protein targets then follow ICMR-NIN 2020's additions for that stage, and Smarty stops setting weight-loss goals."
      />
      {status.loading && !status.data ? (
        <SakhiLoading />
      ) : status.error && !status.data ? (
        <SakhiError message={status.error} onRetry={status.reload} />
      ) : (
        <div className="space-y-6">
          {stage && <Current stage={stage} />}
          <StageForm stage={stage} onSaved={setSaved} />
          <Sources />
        </div>
      )}
    </div>
  );
}

function Current({ stage }: { stage: HerLifeStage }) {
  return (
    <SoftCard tone={stage.active ? 'petal' : 'marigold'}>
      <p className="text-sm font-semibold text-plum-soft">
        {stage.kind === 'pregnant' ? `Due ${formatLong(stage.on)}` : `Baby born ${formatLong(stage.on)}`}
      </p>
      <p className="sakhi-display mt-1 text-3xl font-semibold">{stage.label}</p>
      {stage.active ? (
        <>
          <div className="mt-4 flex flex-wrap gap-4">
            <Stat value={`+${stage.energy_kcal}`} unit="kcal a day" />
            <Stat value={stage.protein_g ? `+${stage.protein_g}` : '+0'} unit="g protein a day" />
          </div>
          <p className="mt-4 text-sm leading-relaxed text-plum-soft">
            Your <Link to="/progress?tab=week" className="font-semibold text-rose underline">coach target</Link> now adds these to
            your formula estimate. Weight forecasts are switched off, because weight changes now aren't a simple calorie
            balance.
            {stage.kind === 'pregnant' && stage.trimester === 1 &&
              ' ICMR-NIN lists no extra protein for the first trimester.'}
          </p>
        </>
      ) : (
        <p className="mt-2 font-medium">{stage.note}</p>
      )}
    </SoftCard>
  );
}

function Stat({ value, unit }: { value: string; unit: string }) {
  return (
    <div className="rounded-2xl bg-white/70 px-5 py-3">
      <p className="text-3xl font-bold">{value}</p>
      <p className="text-sm text-plum-soft">{unit}</p>
    </div>
  );
}

function StageForm({ stage, onSaved }: { stage: HerLifeStage | null; onSaved: (s: HerLifeStage | null) => void }) {
  const today = localToday();
  const [choice, setChoice] = useState<Choice>(stage?.kind ?? 'none');
  const [on, setOn] = useState(stage?.on ?? '');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const out = await api.setLifeStage(choice === 'none' ? null : choice, choice === 'none' ? null : on || null);
      onSaved(out.life_stage);
      setMessage('Saved. Your coach target has been updated.');
    } catch (err) {
      setMessage(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const options: { value: Choice; label: string }[] = [
    { value: 'none', label: 'Neither' },
    { value: 'pregnant', label: "I'm pregnant" },
    { value: 'breastfeeding', label: "I'm breastfeeding" },
  ];

  return (
    <SoftCard>
      <h2 className="sakhi-display flex items-center gap-2 text-2xl font-semibold">
        <Baby className="size-5 text-rose" aria-hidden /> Your stage
      </h2>
      <form onSubmit={submit} className="mt-4 space-y-4">
        <div role="radiogroup" aria-label="Stage" className="flex flex-wrap gap-2">
          {options.map((o) => (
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
        {choice !== 'none' && (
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
        <button type="submit" className={pillClass('primary')} disabled={busy || (choice !== 'none' && !on)}>
          {busy ? 'Saving…' : 'Save'}
        </button>
        {message && <p className="text-sm font-medium">{message}</p>}
      </form>
      <p className="mt-4 text-sm leading-relaxed text-plum-soft">
        This is stored on Smarty's server with your profile (unlike your cycle dates), because your calorie target is
        worked out there. You can change or clear it at any time, and it is included in your data export.
      </p>
    </SoftCard>
  );
}

function Sources() {
  return (
    <SoftCard tone="sage">
      <h2 className="font-semibold">Where the numbers come from</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-relaxed">
        <li>
          ICMR-NIN, Nutrient Requirements for Indians 2020 (brief note): pregnancy +350 kcal a day; breastfeeding +600
          kcal (0-6 months) and +520 kcal (7-12 months).
        </li>
        <li>
          Protein, added to 0.83 g per kg: +9.5 g (2nd trimester), +22 g (3rd trimester), +16.9 g (0-6 months of
          breastfeeding), +13.2 g (6-12 months).
        </li>
        <li>
          ICMR-NIN notes that energy needs in pregnancy depend on your weight, weight gain and activity. Its brief note
          gives no pregnancy values for iron, calcium or folate, so Nourish shows your intake without those targets.
        </li>
        <li>Sakhi gives nutrition information only. Your doctor or midwife's advice comes first.</li>
      </ul>
    </SoftCard>
  );
}
