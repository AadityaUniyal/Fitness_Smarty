import { Link } from 'react-router-dom';
import { cx } from '@/components/ui';
import { api } from '@/lib/api';
import { formatShort } from '@/lib/dates';
import type { HerMealPatterns, Meal } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import { Chandni } from './Chandni';
import { pillClass, SakhiError, SakhiLoading, SakhiTitle, SoftCard } from './parts';

const MEALS: Meal[] = ['breakfast', 'lunch', 'dinner', 'snack'];
const MEAL_LABEL: Record<Meal, string> = { breakfast: 'Breakfast', lunch: 'Lunch', dinner: 'Dinner', snack: 'Snacks' };

/** Meal regularity, protein and fibre: a mirror of one's own eating, with no targets (see the guideline note). */
export function PatternsPage() {
  const data = useAsync(() => api.herMeals(14));
  return (
    <div>
      <SakhiTitle
        title="Meal patterns"
        mood="calm"
        subtitle="How regularly you eat, and the protein and fibre in each meal, over the last 14 days. Helpful if you have PCOS or simply want steadier meals."
      />
      {data.data ? (
        <Body data={data.data} />
      ) : data.error ? (
        <SakhiError message={data.error} onRetry={data.reload} />
      ) : (
        <SakhiLoading />
      )}
      <SoftCard tone="sage" className="mt-8">
        <h2 className="font-semibold">Why there are no targets here</h2>
        <p className="mt-2 text-sm leading-relaxed">
          The 2023 international evidence-based guideline on PCOS (Teede et al., Human Reproduction 38:1655) found no
          evidence that any one diet composition is better than another, and advises flexible, sustainable healthy
          eating that suits you rather than restrictive diets. So Sakhi shows your patterns and doesn't prescribe a PCOS
          diet. It doesn't diagnose or treat PCOS; talk to your doctor about symptoms.
        </p>
      </SoftCard>
    </div>
  );
}

function Body({ data }: { data: HerMealPatterns }) {
  if (data.logged_days === 0) {
    return (
      <SoftCard className="text-center">
        <Chandni mood="calm" size={80} className="mx-auto" />
        <p className="sakhi-display mt-3 text-2xl font-semibold">Nothing logged in the last {data.days} days</p>
        <Link to="/log" className={pillClass('primary', 'mt-5')}>
          Log a meal
        </Link>
      </SoftCard>
    );
  }
  return (
    <div className="space-y-6">
      <div className="grid gap-5 sm:grid-cols-3">
        <SoftCard>
          <p className="text-sm text-plum-soft">Days logged</p>
          <p className="text-4xl font-bold">
            {data.logged_days} <span className="text-base font-medium text-plum-soft">of {data.days}</span>
          </p>
        </SoftCard>
        <SoftCard>
          <p className="text-sm text-plum-soft">Protein per main meal</p>
          <p className="text-4xl font-bold">
            {data.avg_protein_per_main_meal_g ?? '–'} <span className="text-base font-medium text-plum-soft">g</span>
          </p>
        </SoftCard>
        <SoftCard>
          <p className="text-sm text-plum-soft">Fibre a day</p>
          <p className="text-4xl font-bold">
            {data.avg_fibre_g ?? '–'} <span className="text-base font-medium text-plum-soft">g</span>
          </p>
          {data.fibre_coverage !== null && data.fibre_coverage < 0.9 && (
            <p className="mt-1 text-xs text-plum-soft">
              Fibre is known for {Math.round(data.fibre_coverage * 100)}% of your calories (custom foods have none), so
              this is an underestimate.
            </p>
          )}
        </SoftCard>
      </div>

      <SoftCard>
        <h2 className="sakhi-display text-2xl font-semibold">Which meals you logged</h2>
        <p className="mt-1 text-sm text-plum-soft">Out of {data.logged_days} logged days.</p>
        <div className="mt-4 space-y-2">
          {MEALS.map((m) => {
            const share = data.logged_days ? data.days_with[m] / data.logged_days : 0;
            return (
              <div key={m} className="flex items-center gap-3">
                <span className="w-24 text-sm font-semibold">{MEAL_LABEL[m]}</span>
                <div className="h-3 flex-1 rounded-full bg-petal" aria-hidden>
                  <div className="h-3 rounded-full bg-rose" style={{ width: `${share * 100}%` }} />
                </div>
                <span className="w-16 text-right text-sm text-plum-soft">
                  {data.days_with[m]} {data.days_with[m] === 1 ? 'day' : 'days'}
                </span>
              </div>
            );
          })}
        </div>
      </SoftCard>

      <SoftCard>
        <h2 className="sakhi-display text-2xl font-semibold">Day by day</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-plum-soft">
                <th className="py-2 pr-3 font-semibold">Day</th>
                {MEALS.map((m) => (
                  <th key={m} className="py-2 pr-3 font-semibold">
                    {MEAL_LABEL[m]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[...data.by_day].reverse().map((day) => (
                <tr key={day.date} className="border-t border-plum/10">
                  <td className="py-2 pr-3 align-top font-semibold whitespace-nowrap">{formatShort(day.date)}</td>
                  {MEALS.map((m) => {
                    const meal = day.meals.find((x) => x.meal === m);
                    return (
                      <td key={m} className={cx('py-2 pr-3 align-top', !meal && 'text-plum-soft/60')}>
                        {meal ? (
                          <>
                            <span className="block font-semibold whitespace-nowrap">{Math.round(meal.kcal)} kcal</span>
                            <span className="block text-xs whitespace-nowrap text-plum-soft">
                              {meal.protein_g} g protein · {meal.fibre_g} g fibre
                            </span>
                          </>
                        ) : (
                          '—'
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SoftCard>
    </div>
  );
}
