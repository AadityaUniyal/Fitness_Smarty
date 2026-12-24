import { KeyRound, Lock, ShieldCheck, Trash2 } from 'lucide-react';
import { type FormEvent, useEffect, useState } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Reveal } from '@/components/Discreet';
import { cx } from '@/components/ui';
import { api, ApiError, messageOf } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { useDiscreet } from '@/lib/discreet';
import { formatShort, localToday } from '@/lib/dates';
import type { HerVault, Weight } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import { predictNextPeriod } from './cycle/predict';
import { CheckIn } from './CheckIn';
import { CyclePatterns } from './CyclePatterns';
import { CycleRing } from './CycleRing';
import { cycleAdjustedTrend } from './cycle/weightTrend';
import {
  addPeriod,
  changePassphrase,
  createVault,
  currentSession,
  lockVault,
  MIN_PASSPHRASE_LENGTH,
  openVault,
  rememberSession,
  removePeriod,
  setHormonal,
  subscribeVault,
  updateVault,
  type VaultEdit,
  type VaultSession,
} from './cycle/vault';
import { pillClass, SakhiError, SakhiLoading, SakhiTitle, SoftCard } from './parts';

type Stage =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'absent' }
  | { kind: 'locked'; stored: HerVault }
  | { kind: 'open'; session: VaultSession };

const inputClass =
  'w-full rounded-2xl border border-plum/15 bg-white px-4 py-2.5 text-[15px] outline-none focus:border-rose focus:ring-2 focus:ring-rose/20';

export function CyclePage() {
  const user = useUser();
  const discreet = useDiscreet();
  const [stage, setStage] = useState<Stage>(() => {
    const session = currentSession(user.id);
    return session ? { kind: 'open', session } : { kind: 'loading' };
  });

  const load = async () => {
    setStage({ kind: 'loading' });
    try {
      setStage({ kind: 'locked', stored: await api.herVault() });
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setStage({ kind: 'absent' });
      else setStage({ kind: 'error', message: messageOf(e) });
    }
  };

  useEffect(() => {
    if (stage.kind === 'loading') void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage.kind]);

  // Locked elsewhere (the Lock button, or discreet mode when the tab was hidden): back to the unlock screen.
  useEffect(
    () =>
      subscribeVault(() => {
        if (!currentSession(user.id)) setStage((s) => (s.kind === 'open' ? { kind: 'loading' } : s));
      }),
    [user.id],
  );

  const opened = (session: VaultSession) => {
    rememberSession(session);
    setStage({ kind: 'open', session });
  };

  return (
    <div>
      <SakhiTitle
        title={discreet ? 'Tracker' : 'Cycle'}
        mood={stage.kind === 'open' ? 'happy' : 'thinking'}
        subtitle="Log when each period starts and Sakhi estimates when the next one is likely, with an honest range. Your dates are encrypted in this browser before they are saved."
      />
      {stage.kind === 'loading' && <SakhiLoading label="Looking for your vault" />}
      {stage.kind === 'error' && <SakhiError message={stage.message} onRetry={load} />}
      {stage.kind === 'absent' && <SetUp userId={user.id} onOpen={opened} />}
      {stage.kind === 'locked' && <Unlock userId={user.id} stored={stage.stored} onOpen={opened} onReset={load} />}
      {stage.kind === 'open' && <Open session={stage.session} onChange={opened} onLock={lockVault} />}
      <Privacy />
    </div>
  );
}

function SetUp({ userId, onOpen }: { userId: number; onOpen: (s: VaultSession) => void }) {
  const [pass, setPass] = useState('');
  const [again, setAgain] = useState('');
  const [understood, setUnderstood] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (pass !== again) return setError("The two passphrases don't match.");
    setBusy(true);
    setError(null);
    try {
      onOpen(await createVault(userId, pass));
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SoftCard className="max-w-xl">
      <h2 className="sakhi-display flex items-center gap-2 text-2xl font-semibold">
        <KeyRound className="size-5 text-rose" aria-hidden /> Choose a passphrase
      </h2>
      <p className="mt-2 leading-relaxed text-plum-soft">
        It locks your cycle dates. It is never sent to Smarty, so nobody, including us, can read them or reset it.
      </p>
      <form onSubmit={submit} className="mt-5 space-y-3">
        <label className="block">
          <span className="text-sm font-semibold">Passphrase (at least {MIN_PASSPHRASE_LENGTH} characters)</span>
          <input
            type="password"
            autoComplete="new-password"
            className={cx(inputClass, 'mt-1')}
            value={pass}
            onChange={(e) => setPass(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="text-sm font-semibold">Type it again</span>
          <input
            type="password"
            autoComplete="new-password"
            className={cx(inputClass, 'mt-1')}
            value={again}
            onChange={(e) => setAgain(e.target.value)}
          />
        </label>
        <label className="flex items-start gap-2 rounded-2xl bg-marigold-soft p-3 text-sm leading-relaxed">
          <input
            type="checkbox"
            className="mt-1"
            checked={understood}
            onChange={(e) => setUnderstood(e.target.checked)}
          />
          <span>
            I understand that if I forget this passphrase my cycle dates can't be recovered. I can only delete them and
            start again.
          </span>
        </label>
        {error && <p className="text-sm font-medium text-rose-deep">{error}</p>}
        <button
          type="submit"
          className={pillClass('primary')}
          disabled={busy || !understood || pass.length < MIN_PASSPHRASE_LENGTH}
        >
          {busy ? 'Locking…' : 'Create my vault'}
        </button>
      </form>
    </SoftCard>
  );
}

function Unlock({
  userId,
  stored,
  onOpen,
  onReset,
}: {
  userId: number;
  stored: HerVault;
  onOpen: (s: VaultSession) => void;
  onReset: () => void;
}) {
  const [pass, setPass] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [forgot, setForgot] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onOpen(await openVault(userId, pass, stored));
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const startOver = async () => {
    setBusy(true);
    try {
      await api.deleteHerVault();
      onReset();
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  };

  return (
    <SoftCard className="max-w-xl">
      <h2 className="sakhi-display flex items-center gap-2 text-2xl font-semibold">
        <Lock className="size-5 text-rose" aria-hidden /> Unlock your cycle dates
      </h2>
      <form onSubmit={submit} className="mt-4 space-y-3">
        <label className="block">
          <span className="text-sm font-semibold">Passphrase</span>
          <input
            type="password"
            autoComplete="current-password"
            className={cx(inputClass, 'mt-1')}
            value={pass}
            onChange={(e) => setPass(e.target.value)}
          />
        </label>
        {error && <p className="text-sm font-medium text-rose-deep">{error}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" className={pillClass('primary')} disabled={busy || !pass}>
            {busy ? 'Unlocking…' : 'Unlock'}
          </button>
          <button
            type="button"
            className="text-sm font-semibold text-plum-soft underline"
            onClick={() => setForgot(true)}
          >
            Forgot it?
          </button>
        </div>
      </form>
      {forgot && (
        <div className="mt-5 rounded-2xl bg-marigold-soft p-4 text-sm leading-relaxed">
          <p>
            Nobody can recover a forgotten passphrase, because it was never sent anywhere. You can delete the locked
            dates and start a new vault. This can't be undone.
          </p>
          <button type="button" className={pillClass('quiet', 'mt-3')} disabled={busy} onClick={startOver}>
            <Trash2 className="size-4" aria-hidden /> Delete my cycle dates
          </button>
        </div>
      )}
    </SoftCard>
  );
}

function Open({
  session,
  onChange,
  onLock,
}: {
  session: VaultSession;
  onChange: (s: VaultSession) => void;
  onLock: () => void;
}) {
  const today = localToday();
  const [start, setStart] = useState(today);
  const [end, setEnd] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [newPass, setNewPass] = useState('');
  const [passNote, setPassNote] = useState<string | null>(null);

  const apply = async (edit: VaultEdit) => {
    setBusy(true);
    setError(null);
    try {
      onChange(await updateVault(session, edit));
      return true;
    } catch (err) {
      setError(messageOf(err));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (await apply(addPeriod(start, end || null, today))) setEnd('');
  };

  const rekey = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setPassNote(null);
    try {
      onChange(await changePassphrase(session, newPass));
      setNewPass('');
      setPassNote('Passphrase changed. Use the new one from now on.');
    } catch (err) {
      setPassNote(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const periods = session.data.periods;
  const hormonal = Boolean(session.data.settings.hormonal);
  const status = useAsync(() => api.herStatus().catch(() => null));
  const stage = status.data?.life_stage?.active ? status.data.life_stage.kind : null;
  const afterMenopause = stage === 'postmenopause';
  // Bleeds on hormonal contraception are withdrawal bleeds, and after menopause there is no cycle to predict.
  const next = hormonal || afterMenopause ? null : predictNextPeriod(periods.map((p) => p.start));
  const weights = useAsync(() => api.weights(90).catch(() => [] as Weight[]));
  const phaseFlag = useAsync(() => api.phaseFlag().catch(() => ({ share_luteal_flag: false, late_luteal: false })));
  const weightTrend =
    weights.data && weights.data.length >= 2 && periods.length >= 1
      ? cycleAdjustedTrend(
          weights.data,
          periods.map((p) => p.start),
          next?.forecast.mean ?? 29.3,
        )
      : null;

  async function togglePhaseShare(checked: boolean) {
    const latestBump = weightTrend?.points.at(-1)?.luteal_bump ?? 0;
    await api.setPhaseFlag(checked, checked && latestBump >= 0.4);
    phaseFlag.reload();
  }

  return (
    <div className="space-y-6">
      {next ? (
        <Reveal label="Show prediction">
          <Prediction next={next} today={today} />
        </Reveal>
      ) : null}
      {!afterMenopause && <Contraception on={hormonal} busy={busy} onSet={(on) => void apply(setHormonal(on))} />}
      <CheckIn session={session} onChange={onChange} stage={stage} />
      <CyclePatterns data={session.data} today={today} stage={stage} />
      {weightTrend && weightTrend.points.length >= 2 && (
        <SoftCard>
          <h2 className="sakhi-display text-2xl font-semibold">Cycle-adjusted weight trend</h2>
          <p className="mt-1 text-sm leading-relaxed text-plum-soft">
            {weightTrend.estimated_water_kg >= 0.2
              ? `Sakhi estimates about +${weightTrend.estimated_water_kg} kg of pre-period water weight in your logs; the adjusted line smooths that out.`
              : 'No strong pre-period water spike detected yet, so the adjusted line tracks your regular trend.'}{' '}
            Computed in this browser only — your cycle dates never leave this device, and your server-side coach target
            stays unchanged.
          </p>
          <div className="mt-4 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={weightTrend.points}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgb(255 255 255 / 0.08)" />
                <XAxis dataKey="date" tickFormatter={formatShort} tick={{ fontSize: 12, fill: '#a3a3aa' }} />
                <YAxis domain={['auto', 'auto']} tick={{ fontSize: 12, fill: '#a3a3aa' }} width={42} />
                <Tooltip
                  labelFormatter={(v) => formatShort(String(v))}
                  contentStyle={{
                    borderRadius: 14,
                    border: '1px solid rgb(255 255 255 / 0.1)',
                    background: '#1c1c1f',
                    color: '#f3f3ef',
                    fontSize: 14,
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="weight_kg"
                  name="Scale (kg)"
                  stroke="#6b6b73"
                  dot={{ r: 2 }}
                  strokeWidth={1}
                />
                <Line
                  type="monotone"
                  dataKey="raw_trend_kg"
                  name="Raw trend"
                  stroke="#a3a3aa"
                  dot={false}
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
                <Line
                  type="monotone"
                  dataKey="adjusted_trend_kg"
                  name="Cycle-adjusted"
                  stroke="#b69cff"
                  dot={false}
                  strokeWidth={2.5}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
          {phaseFlag.data && (
            <label className="mt-4 flex items-start gap-2.5 rounded-2xl bg-marigold-soft p-3 text-xs leading-relaxed text-plum">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={phaseFlag.data.share_luteal_flag}
                onChange={(e) => void togglePhaseShare(e.target.checked)}
              />
              <span>
                <strong>Opt in:</strong> let my calorie coach know when this week is a late-luteal week so it holds
                calories steady during pre-period water retention. (Less private: tells the server the coarse weekly
                flag, never your dates.)
              </span>
            </label>
          )}
        </SoftCard>
      )}

      <SoftCard>
        <h2 className="sakhi-display text-2xl font-semibold">Log a period</h2>
        <form onSubmit={add} className="mt-4 flex flex-wrap items-end gap-3">
          <label className="block">
            <span className="text-sm font-semibold">First day</span>
            <input
              type="date"
              max={today}
              className={cx(inputClass, 'mt-1')}
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label className="block">
            <span className="text-sm font-semibold">Last day (optional)</span>
            <input
              type="date"
              max={today}
              className={cx(inputClass, 'mt-1')}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
          <button type="submit" className={pillClass('primary')} disabled={busy || !start}>
            {busy ? 'Saving…' : 'Save'}
          </button>
        </form>
        {error && <p className="mt-3 text-sm font-medium text-rose-deep">{error}</p>}

        {periods.length > 0 && (
          <ul className="mt-6 divide-y divide-plum/10" aria-label="Logged periods">
            {[...periods].reverse().map((p) => (
              <li key={p.start} className="flex items-center justify-between py-2.5">
                <span>
                  <span className="font-semibold">{formatShort(p.start)}</span>
                  {p.end && <span className="text-plum-soft"> to {formatShort(p.end)}</span>}
                </span>
                <button
                  type="button"
                  className="rounded-full p-2 text-plum-soft hover:bg-petal hover:text-rose-deep"
                  aria-label={`Delete the period from ${formatShort(p.start)}`}
                  disabled={busy}
                  onClick={() => void apply(removePeriod(p.start))}
                >
                  <Trash2 className="size-4" aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        )}
      </SoftCard>

      <SoftCard tone="faint">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-plum-soft">
            Unlocked in this tab only. Closing or reloading it locks the vault again.
          </p>
          <button type="button" className={pillClass('quiet')} onClick={onLock}>
            <Lock className="size-4" aria-hidden /> Lock now
          </button>
        </div>
        <form onSubmit={rekey} className="mt-4 flex flex-wrap items-end gap-3">
          <label className="block">
            <span className="text-sm font-semibold">New passphrase</span>
            <input
              type="password"
              autoComplete="new-password"
              className={cx(inputClass, 'mt-1')}
              value={newPass}
              onChange={(e) => setNewPass(e.target.value)}
            />
          </label>
          <button
            type="submit"
            className={pillClass('quiet')}
            disabled={busy || newPass.length < MIN_PASSPHRASE_LENGTH}
          >
            Change passphrase
          </button>
        </form>
        {passNote && <p className="mt-2 text-sm">{passNote}</p>}
      </SoftCard>
    </div>
  );
}

function Prediction({ next, today }: { next: NonNullable<ReturnType<typeof predictNextPeriod>>; today: string }) {
  const late = today > next.p80.to;
  return (
    <SoftCard tone="petal">
      <div className="flex flex-col items-center gap-6 sm:flex-row sm:items-start">
        <CycleRing next={next} today={today} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-bold tracking-[0.14em] text-muted uppercase">Next period</p>
          <p className="sakhi-display mt-2 text-4xl">Around {formatShort(next.likely)}</p>
          <p className="mt-2 leading-relaxed">
            Likely between <strong>{formatShort(next.p50.from)}</strong> and <strong>{formatShort(next.p50.to)}</strong>{' '}
            (about half of cycles), and between <strong>{formatShort(next.p80.from)}</strong> and{' '}
            <strong>{formatShort(next.p80.to)}</strong> for about 8 in 10.
          </p>
          <p className="mt-3 text-sm leading-relaxed text-plum-soft">
            {next.basis === 'personal'
              ? `Based on your last ${next.forecast.used} cycles, starting from typical cycle lengths.`
              : 'A rough guess from typical cycle lengths; ranges this early are less reliable. Log two or more periods for an estimate based on you.'}
            {next.forecast.excluded.length > 0 &&
              ` ${next.forecast.excluded.length} cycle${next.forecast.excluded.length > 1 ? 's were' : ' was'} left out as unusually short or long (often a missed log).`}
          </p>
        </div>
      </div>
      {late && (
        <p className="mt-3 rounded-2xl bg-white/70 p-3 text-sm leading-relaxed">
          This period is later than your usual range. Cycles do vary; if you're worried, talk to a doctor.
        </p>
      )}
    </SoftCard>
  );
}

function Privacy() {
  return (
    <SoftCard tone="sage" className="mt-8">
      <h2 className="flex items-center gap-2 font-semibold">
        <ShieldCheck className="size-5 text-sage" aria-hidden /> What Smarty can and can't see
      </h2>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-relaxed">
        <li>
          Your dates are encrypted in this browser (AES-256-GCM, key from your passphrase). The server stores ciphertext
          only.
        </li>
        <li>
          The server can see that you have a vault, roughly how big it is (in 1 KB steps) and when it was last saved.
        </li>
        <li>
          The predictions are worked out in your browser too. Like any web app, this one trusts the code Smarty serves
          to your browser.
        </li>
      </ul>
    </SoftCard>
  );
}

function Contraception({ on, busy, onSet }: { on: boolean; busy: boolean; onSet: (on: boolean) => void }) {
  return (
    <SoftCard tone={on ? 'petal' : 'white'}>
      <label className="flex items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 size-4 accent-rose"
          checked={on}
          disabled={busy}
          onChange={(e) => onSet(e.target.checked)}
        />
        <span>
          <span className="font-bold">I use hormonal contraception</span>
          <span className="mt-1 block text-sm leading-relaxed text-muted">
            The pill, patch, ring, implant, injection or a hormonal IUD. Bleeds on these are withdrawal bleeds rather
            than a natural cycle, so Sakhi pauses predictions, patterns and cycle-length notes while this is on. Logged
            bleeding still brings the period-day support on Train, Home and Eat.
          </span>
        </span>
      </label>
    </SoftCard>
  );
}
