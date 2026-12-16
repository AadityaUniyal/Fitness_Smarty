import { Footprints, Plus } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Badge, Button, Card, InlineError, Input, Select } from '@/components/ui';
import { flushActivityOutbox, submitActivityDay, submitCardio } from '@/lib/activityOutbox';
import { api, messageOf } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { localToday } from '@/lib/dates';
import type { CardioKind } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

export function ActivityCard() {
  const user = useUser();
  const today = localToday();
  const act = useAsync(() => api.activity(14));
  const todayRow = act.data?.days.find((d) => d.day === today);

  const [steps, setSteps] = useState('');
  const [sleepHours, setSleepHours] = useState('');
  const [waterMl, setWaterMl] = useState('');
  const [savingDay, setSavingDay] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [cardioKind, setCardioKind] = useState<CardioKind>('walk');
  const [cardioMin, setCardioMin] = useState('25');
  const [savingCardio, setSavingCardio] = useState(false);

  useEffect(() => {
    if (!todayRow) return;
    if (todayRow.steps !== null) setSteps(String(todayRow.steps));
    if (todayRow.sleep_min !== null) setSleepHours((todayRow.sleep_min / 60).toFixed(1));
    if (todayRow.water_ml !== null) setWaterMl(String(todayRow.water_ml));
  }, [todayRow]);

  useEffect(() => {
    const onOnline = () => {
      void flushActivityOutbox(user.id).then((n) => {
        if (n > 0) act.reload();
      });
    };
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, [user.id, act]);

  async function saveMetrics(e: FormEvent) {
    e.preventDefault();
    setSavingDay(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await submitActivityDay(user.id, {
        day: today,
        steps: steps.trim() ? Math.round(Number(steps)) : null,
        sleep_min: sleepHours.trim() ? Math.round(Number(sleepHours) * 60) : null,
        water_ml: waterMl.trim() ? Math.round(Number(waterMl)) : null,
      });
      setStatusMsg(res === 'queued' ? 'Saved offline — will sync when online.' : 'Saved.');
      if (res === 'synced') act.reload();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSavingDay(false);
    }
  }

  async function logCardio(e: FormEvent) {
    e.preventDefault();
    const mins = Math.round(Number(cardioMin));
    if (!(mins >= 1 && mins <= 600)) return;
    setSavingCardio(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await submitCardio(user.id, { day: today, kind: cardioKind, minutes: mins });
      setStatusMsg(res === 'queued' ? 'Cardio saved offline — will sync when online.' : 'Cardio logged.');
      if (res === 'synced') act.reload();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSavingCardio(false);
    }
  }

  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          <Footprints className="size-5" aria-hidden /> Daily check-in
        </span>
      }
      action={
        act.data ? <Badge tone="sun">{act.data.weekly_cardio_minutes} min cardio this wk</Badge> : undefined
      }
    >
      <form onSubmit={saveMetrics} className="grid grid-cols-3 gap-2">
        <label className="text-xs font-bold">
          Steps
          <Input
            type="number"
            inputMode="numeric"
            min={0}
            max={100000}
            placeholder="7500"
            value={steps}
            onChange={(e) => setSteps(e.target.value)}
            className="mt-1"
          />
        </label>
        <label className="text-xs font-bold">
          Sleep (hrs)
          <Input
            type="number"
            inputMode="decimal"
            step="0.5"
            min={0}
            max={24}
            placeholder="7.5"
            value={sleepHours}
            onChange={(e) => setSleepHours(e.target.value)}
            className="mt-1"
          />
        </label>
        <label className="text-xs font-bold">
          Water (ml)
          <Input
            type="number"
            inputMode="numeric"
            step="250"
            min={0}
            max={15000}
            placeholder="2000"
            value={waterMl}
            onChange={(e) => setWaterMl(e.target.value)}
            className="mt-1"
          />
        </label>
        <div className="col-span-3 flex items-center justify-between gap-2 pt-1">
          <Button type="submit" size="sm" variant="secondary" loading={savingDay}>
            Save day
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => setWaterMl(String((Number(waterMl) || 0) + 250))}
          >
            <Plus className="size-3.5" aria-hidden /> 250 ml
          </Button>
        </div>
      </form>

      <form onSubmit={logCardio} className="mt-3 flex flex-wrap items-end gap-2 border-t border-ink/15 pt-3">
        <Select
          aria-label="Cardio type"
          value={cardioKind}
          onChange={(e) => setCardioKind(e.target.value as CardioKind)}
          className="w-28"
        >
          <option value="walk">Walk</option>
          <option value="run">Run</option>
          <option value="cycle">Cycle</option>
          <option value="swim">Swim</option>
          <option value="sport">Sport</option>
          <option value="other">Other</option>
        </Select>
        <Input
          aria-label="Cardio minutes"
          type="number"
          inputMode="numeric"
          min={1}
          max={600}
          value={cardioMin}
          onChange={(e) => setCardioMin(e.target.value)}
          className="w-20"
        />
        <Button type="submit" size="sm" variant="lime" loading={savingCardio}>
          + Cardio
        </Button>
      </form>
      <p className="mt-2 text-xs text-ink-soft">
        Tracked for trends only — your calorie target already reflects your real burn.
      </p>
      {statusMsg && <p className="mt-1.5 text-xs font-bold text-ink">{statusMsg}</p>}
      <InlineError message={error} />
    </Card>
  );
}
