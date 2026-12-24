import { Link } from 'react-router-dom';
import { useState } from 'react';
import { cx } from '@/components/ui';
import { api } from '@/lib/api';
import { formatShort } from '@/lib/dates';
import type { HerDay, HerNutrient, HerNutrients } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import { Chandni } from './Chandni';
import { pillClass, SakhiError, SakhiLoading, SakhiTitle, SoftCard } from './parts';
import { SuggestionsCard } from './Suggestions';

const RANGES = [7, 30] as const;

const fmt = (n: number) => (n >= 100 ? Math.round(n).toLocaleString('en-IN') : n.toFixed(1));

export function NourishPage() {
  const [days, setDays] = useState<(typeof RANGES)[number]>(7);
  const summary = useAsync(() => api.herNutrients(days), [days]);
  const status = useAsync(api.herStatus);
  const stage = status.data?.life_stage;
  // Pregnancy and breastfeeding change these needs and ICMR-NIN's brief note gives no values for them.
  const noTargets = !!stage?.active && (stage.kind === 'pregnant' || stage.kind === 'breastfeeding');
  const afterMenopause = !!stage?.active && stage.kind === 'postmenopause';

  return (
    <div>
      <SakhiTitle
        title="Nourish"
        mood="happy"
        subtitle="Iron, calcium and folate from the meals you log in Smarty, against ICMR-NIN 2020 targets for adult women."
      />
      <div
        role="radiogroup"
        aria-label="Period"
        className="mb-6 inline-flex gap-1 rounded-full bg-white/60 p-1 shadow-soft"
      >
        {RANGES.map((r) => (
          <button
            key={r}
            type="button"
            role="radio"
            aria-checked={days === r}
            onClick={() => setDays(r)}
            className={cx(
              'rounded-full px-4 py-1.5 text-sm font-semibold transition-colors',
              days === r ? 'bg-plum text-blush' : 'text-plum-soft hover:text-plum',
            )}
          >
            Last {r} days
          </button>
        ))}
      </div>

      {noTargets && (
        <SoftCard tone="petal" className="mb-6">
          <p className="leading-relaxed">
            You've told Sakhi you're {stage?.kind === 'pregnant' ? 'pregnant' : 'breastfeeding'}. ICMR-NIN's brief note
            lists no iron, calcium or folate values for this stage, so these are shown without targets. Your doctor or
            midwife's advice, including any supplements, comes first.
          </p>
        </SoftCard>
      )}
      {afterMenopause && (
        <SoftCard tone="petal" className="mb-6">
          <p className="leading-relaxed">
            The iron target is ICMR-NIN's figure for adult women, which allows for blood lost in periods. Without
            periods you likely need less (the US Institute of Medicine sets 8 mg a day for women over 50, against 18 mg
            before). ICMR-NIN's brief note lists no separate value after menopause, so the bar still uses the adult
            figure. Ask your doctor before taking iron or calcium supplements.
          </p>
        </SoftCard>
      )}
      {summary.data ? (
        <Summary data={summary.data} noTargets={noTargets} />
      ) : summary.error ? (
        <SakhiError message={summary.error} onRetry={summary.reload} />
      ) : (
        <SakhiLoading />
      )}
    </div>
  );
}

function Summary({ data, noTargets }: { data: HerNutrients; noTargets: boolean }) {
  if (data.logged_days === 0) {
    return (
      <SoftCard className="text-center">
        <Chandni mood="calm" size={80} className="mx-auto" />
        <p className="sakhi-display mt-3 text-2xl font-semibold">Nothing logged in the last {data.days} days</p>
        <p className="mt-2 text-plum-soft">
          Meals you log in Smarty show up here. There's nothing separate to fill in.
        </p>
        <Link to="/log" className={pillClass('primary', 'mt-5')}>
          Log a meal
        </Link>
      </SoftCard>
    );
  }
  return (
    <div className="space-y-5">
      <Coverage coverage={data.coverage} />
      <div className="grid gap-5 md:grid-cols-3">
        {data.nutrients.map((n) => (
          <NutrientCard
            key={n.key}
            nutrient={n}
            daily={data.daily}
            loggedDays={data.logged_days}
            noTargets={noTargets}
          />
        ))}
      </div>
      <SuggestionsCard days={data.days} />
      <HowToRead source={data.source} />
    </div>
  );
}

/** Foods without micronutrient data count as zero, so the totals can only be too low: say how much is missing. */
function Coverage({ coverage }: { coverage: number | null }) {
  if (coverage === null || coverage >= 0.9) return null;
  const pct = Math.round(coverage * 100);
  return (
    <SoftCard tone="marigold" className="py-4">
      <p className="text-[15px] leading-relaxed">
        <strong className="font-semibold">These totals are low by an unknown amount.</strong> Only {pct}% of the
        calories you logged came from foods whose iron, calcium and folate are known. Foods you typed in yourself, and
        iron and calcium in white bread and Marie biscuit, count as zero.
      </p>
    </SoftCard>
  );
}

export function NutrientCard({
  nutrient: n,
  daily,
  loggedDays,
  noTargets = false,
}: {
  nutrient: HerNutrient;
  daily: HerDay[];
  loggedDays: number;
  noTargets?: boolean;
}) {
  const avg = n.average ?? 0;
  if (noTargets) {
    return (
      <SoftCard>
        <h2 className="sakhi-display text-2xl font-semibold">{n.label}</h2>
        <p className="mt-3">
          <span className="text-4xl font-bold tracking-tight">{fmt(avg)}</span>{' '}
          <span className="text-plum-soft">{n.unit} a day</span>
        </p>
        <p className="mt-2 text-sm text-plum-soft">
          Average over {loggedDays} logged {loggedDays === 1 ? 'day' : 'days'}.
        </p>
      </SoftCard>
    );
  }
  const max = Math.max(n.rda * 1.2, avg);
  const pct = (v: number) => `${Math.min(100, (v / max) * 100)}%`;
  const met = avg >= n.ear;
  return (
    <SoftCard>
      <h2 className="sakhi-display text-2xl font-semibold">{n.label}</h2>
      <p className="mt-3">
        <span className="text-4xl font-bold tracking-tight">{fmt(avg)}</span>{' '}
        <span className="text-plum-soft">{n.unit} a day</span>
      </p>
      <p className={cx('mt-1 text-sm font-semibold', met ? 'text-sage' : 'text-marigold')}>
        {met ? 'At or above the average requirement' : `${fmt(n.ear - avg)} ${n.unit} short of the average requirement`}
      </p>

      {/* EAR and RDA can sit close together (calcium 800 and 1,000), so one label goes above and one below. */}
      <div className="relative mt-9 mb-9" aria-hidden>
        <div className="h-3 rounded-full bg-petal" />
        <div
          className={cx('absolute inset-y-0 left-0 rounded-full', met ? 'bg-sage' : 'bg-marigold')}
          style={{ width: pct(avg) }}
        />
        {[
          { at: n.rda, label: 'RDA', above: true },
          { at: n.ear, label: 'EAR', above: false },
        ].map((m) => (
          <div
            key={m.label}
            className="absolute -inset-y-1 w-0.5 -translate-x-1/2 rounded bg-plum"
            style={{ left: pct(m.at) }}
          >
            <span
              className={cx(
                'absolute left-1/2 -translate-x-1/2 text-[11px] font-semibold whitespace-nowrap text-plum-soft',
                m.above ? 'bottom-full mb-0.5' : 'top-full mt-0.5',
              )}
            >
              {m.label} {fmt(m.at)}
            </span>
          </div>
        ))}
      </div>

      <p className="text-sm text-plum-soft">
        {n.days_at_ear} of {loggedDays} logged {loggedDays === 1 ? 'day' : 'days'} reached the EAR.
      </p>
      <ul className="mt-2 flex flex-wrap gap-1.5" aria-label={`${n.label} by day`}>
        {daily.map((d) => {
          const ok = d[n.key] >= n.ear;
          return (
            <li
              key={d.date}
              title={`${formatShort(d.date)}: ${fmt(d[n.key])} ${n.unit}`}
              className={cx('size-3.5 rounded-full', ok ? 'bg-sage' : 'border-2 border-marigold bg-white')}
            >
              <span className="sr-only">
                {formatShort(d.date)}: {fmt(d[n.key])} {n.unit}, {ok ? 'reached' : 'below'} the EAR
              </span>
            </li>
          );
        })}
      </ul>
    </SoftCard>
  );
}

function HowToRead({ source }: { source: string }) {
  return (
    <SoftCard tone="petal">
      <h2 className="sakhi-display text-2xl font-semibold">How to read this</h2>
      <dl className="mt-4 grid gap-4 text-[15px] leading-relaxed sm:grid-cols-2">
        <div>
          <dt className="font-semibold">EAR, the average requirement</dt>
          <dd className="text-plum-soft">
            What half of healthy adult women need. ICMR-NIN suggests planning one person's diet against it.
          </dd>
        </div>
        <div>
          <dt className="font-semibold">RDA, the recommended allowance</dt>
          <dd className="text-plum-soft">Set higher, so that nearly every healthy woman's need is covered.</dd>
        </div>
        <div>
          <dt className="font-semibold">Averages</dt>
          <dd className="text-plum-soft">
            Per day you logged anything, so days you didn't log don't drag them down. A day with a forgotten meal will.
          </dd>
        </div>
        <div>
          <dt className="font-semibold">Who these targets are for</dt>
          <dd className="text-plum-soft">
            Adult women who are not pregnant or breastfeeding. Needs in pregnancy differ; ask your doctor.
          </dd>
        </div>
      </dl>
      <p className="mt-5 text-sm text-plum-soft">
        Targets: {source}. Food values: the Indian Nutrient Databank (INDB), computed from the grams you logged.
      </p>
    </SoftCard>
  );
}
