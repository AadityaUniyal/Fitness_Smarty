import { Check, PenLine } from 'lucide-react';
import { useState } from 'react';
import { cx } from '@/components/ui';
import { messageOf } from '@/lib/api';
import { addDays, formatShort, localToday } from '@/lib/dates';
import type { LifeStageKind } from '@/lib/types';
import {
  FLOWS,
  MENOPAUSE_SYMPTOMS,
  setDayLog,
  SYMPTOMS,
  updateVault,
  type DayLog,
  type Flow,
  type Symptom,
  type VaultSession,
} from './cycle/vault';
import { pillClass, SoftCard } from './parts';

const ENERGY: { value: NonNullable<DayLog['energy']>; label: string }[] = [
  { value: 1, label: 'Drained' },
  { value: 2, label: 'Low' },
  { value: 3, label: 'OK' },
  { value: 4, label: 'Good' },
  { value: 5, label: 'Great' },
];
const FLOW_LABELS: Record<Flow, string> = { spotting: 'Spotting', light: 'Light', medium: 'Medium', heavy: 'Heavy' };

const chip = (on: boolean) =>
  cx(
    'rounded-full border px-3.5 py-1.5 text-sm font-bold transition-colors',
    on ? 'border-moon bg-moon text-night' : 'border-line bg-raised text-muted hover:text-fg',
  );

/** A ten-second check-in: energy, flow and symptoms for a day, saved encrypted in the vault. */
export function CheckIn({
  session,
  onChange,
  stage = null,
}: {
  session: VaultSession;
  onChange: (s: VaultSession) => void;
  stage?: LifeStageKind | null;
}) {
  const today = localToday();
  const menopause = stage === 'perimenopause' || stage === 'postmenopause';
  const [day, setDay] = useState(today);
  const saved = session.data.days[day] ?? {};
  const [log, setLog] = useState<DayLog>(saved);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const pickDay = (next: string) => {
    setDay(next);
    setLog(session.data.days[next] ?? {});
    setNote(null);
  };
  const toggleSymptom = (s: Symptom) => {
    const has = log.symptoms?.includes(s);
    setLog({ ...log, symptoms: has ? log.symptoms!.filter((x) => x !== s) : [...(log.symptoms ?? []), s] });
  };
  const save = async () => {
    setBusy(true);
    setNote(null);
    try {
      onChange(await updateVault(session, setDayLog(day, log, today)));
      setNote('Saved, encrypted on this device.');
    } catch (e) {
      setNote(messageOf(e));
    } finally {
      setBusy(false);
    }
  };

  const recent = [0, 1, 2, 3, 4, 5, 6].map((n) => addDays(today, -n));
  const changed = JSON.stringify(log) !== JSON.stringify(saved);
  return (
    <SoftCard>
      <h2 className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] text-muted uppercase">
        <PenLine className="size-4 text-moon" aria-hidden /> Check in
      </h2>
      <div role="radiogroup" aria-label="Day" className="mt-3 flex gap-1.5 overflow-x-auto pb-1">
        {recent.map((d) => (
          <button
            key={d}
            type="button"
            role="radio"
            aria-checked={d === day}
            onClick={() => pickDay(d)}
            className={cx(chip(d === day), 'relative whitespace-nowrap')}
          >
            {d === today ? 'Today' : formatShort(d)}
            {session.data.days[d] && (
              <span className="absolute -top-0.5 -right-0.5 size-2 rounded-full bg-sage" aria-label="checked in" />
            )}
          </button>
        ))}
      </div>

      <fieldset className="mt-5">
        <legend className="text-sm font-bold">Energy</legend>
        <div role="radiogroup" aria-label="Energy" className="mt-2 flex flex-wrap gap-1.5">
          {ENERGY.map((e) => (
            <button
              key={e.value}
              type="button"
              role="radio"
              aria-checked={log.energy === e.value}
              onClick={() => setLog({ ...log, energy: log.energy === e.value ? undefined : e.value })}
              className={chip(log.energy === e.value)}
            >
              {e.label}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset className="mt-5">
        <legend className="text-sm font-bold">Bleeding</legend>
        <div role="radiogroup" aria-label="Bleeding" className="mt-2 flex flex-wrap gap-1.5">
          {FLOWS.map((f) => (
            <button
              key={f}
              type="button"
              role="radio"
              aria-checked={log.flow === f}
              onClick={() => setLog({ ...log, flow: log.flow === f ? undefined : f })}
              className={chip(log.flow === f)}
            >
              {FLOW_LABELS[f]}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset className="mt-5">
        <legend className="text-sm font-bold">Anything else?</legend>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {(Object.keys(SYMPTOMS) as Symptom[])
            .filter((s) => menopause || !MENOPAUSE_SYMPTOMS.includes(s) || log.symptoms?.includes(s))
            .map((s) => (
              <button
                key={s}
                type="button"
                aria-pressed={Boolean(log.symptoms?.includes(s))}
                onClick={() => toggleSymptom(s)}
                className={chip(Boolean(log.symptoms?.includes(s)))}
              >
                {SYMPTOMS[s]}
              </button>
            ))}
        </div>
      </fieldset>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button type="button" className={pillClass('primary')} disabled={busy || !changed} onClick={() => void save()}>
          <Check className="size-4" aria-hidden />
          {day === today ? "Save today's check-in" : `Save ${formatShort(day)}`}
        </button>
        {note && (
          <p role="status" className="text-sm text-muted">
            {note}
          </p>
        )}
      </div>
      {stage === 'postmenopause' && log.flow ? (
        <p className="mt-4 rounded-2xl bg-marigold-soft p-3 text-sm leading-relaxed">
          <strong>Bleeding after menopause should be checked by a doctor,</strong> even if it's only a small amount or
          it's only happened once. Most causes aren't serious, but it always needs looking at.
        </p>
      ) : (
        log.flow === 'heavy' && (
          <p className="mt-4 rounded-2xl bg-marigold-soft p-3 text-sm leading-relaxed">
            Very heavy bleeding (soaking through a pad or tampon every hour for several hours in a row, or periods
            longer than 7 days) can lower your iron. If that's you, it's worth seeing a doctor.
          </p>
        )
      )}
    </SoftCard>
  );
}
