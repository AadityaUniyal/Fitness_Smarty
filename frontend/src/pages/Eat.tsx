import { Suspense } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Segmented, Spinner } from '@/components/ui';
import { TodayPage } from './Today';
import { lazyRetry } from '@/lib/lazyRetry';

const PlanPage = lazyRetry(() => import('./Plan').then((m) => ({ default: m.PlanPage })));

type View = 'today' | 'plan';

/** Eat: today's food log and the meal plan, side by side under one tab. */
export function EatPage() {
  const [params, setParams] = useSearchParams();
  const view: View = params.get('view') === 'plan' ? 'plan' : 'today';
  return (
    <div className="space-y-4">
      <div className="sticky top-[4.25rem] z-10 -mx-1 bg-bg/95 px-1 py-2 backdrop-blur">
        <Segmented
          label="Eat sections"
          value={view}
          onChange={(next) => setParams(next === 'today' ? {} : { view: next }, { replace: true })}
          options={[
            { value: 'today', label: "Today's food" },
            { value: 'plan', label: 'Meal plan' },
          ]}
        />
      </div>
      {view === 'today' ? (
        <TodayPage />
      ) : (
        <Suspense fallback={<Spinner />}>
          <PlanPage />
        </Suspense>
      )}
    </div>
  );
}
