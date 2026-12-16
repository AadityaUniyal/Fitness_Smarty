import { useState } from 'react';
import { cx } from '@/components/ui';
import { api } from '@/lib/api';
import type { HerSuggestionItem, HerSuggestions } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import { SakhiError, SakhiLoading, SoftCard } from './parts';

const BUDGETS = [150, 250, 400] as const;
const NONVEG_KEY = 'sakhi.nonveg';

const amount = (n: number) => (n >= 100 ? Math.round(n).toLocaleString('en-IN') : n.toFixed(1));

/** A few everyday foods that would close this period's gaps, from the greedy search in backend/app/her/suggest.py. */
export function SuggestionsCard({ days }: { days: number }) {
  const [budget, setBudget] = useState<(typeof BUDGETS)[number]>(250);
  const [nonveg, setNonveg] = useState(() => localStorage.getItem(NONVEG_KEY) === '1');
  const result = useAsync(() => api.herSuggestions(days, budget, !nonveg), [days, budget, nonveg]);

  const toggleNonveg = (value: boolean) => {
    setNonveg(value);
    localStorage.setItem(NONVEG_KEY, value ? '1' : '0');
  };

  return (
    <SoftCard>
      <h2 className="sakhi-display text-2xl font-semibold">Ways to close the gap</h2>
      <p className="mt-1 text-[15px] text-plum-soft">
        Up to three everyday foods that would bring your daily average up to each requirement, adding as few calories as
        possible.
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3">
        <div role="radiogroup" aria-label="Most calories to add" className="inline-flex gap-1 rounded-full bg-petal p-1">
          {BUDGETS.map((b) => (
            <button
              key={b}
              type="button"
              role="radio"
              aria-checked={budget === b}
              onClick={() => setBudget(b)}
              className={cx(
                'rounded-full px-3 py-1 text-sm font-semibold transition-colors',
                budget === b ? 'bg-plum text-blush' : 'text-plum-soft hover:text-plum',
              )}
            >
              Up to {b} kcal
            </button>
          ))}
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={nonveg}
            onChange={(e) => toggleNonveg(e.target.checked)}
            className="size-4 accent-rose"
          />
          Include eggs and fish
        </label>
      </div>

      <div className="mt-5">
        {result.data ? (
          <Body data={result.data} />
        ) : result.error ? (
          <SakhiError message={result.error} onRetry={result.reload} />
        ) : (
          <SakhiLoading label="Finding foods" />
        )}
      </div>

      <p className="mt-5 text-xs leading-relaxed text-plum-soft">
        How these are picked: one portion at a time, the food that closes the most of your gaps per calorie, preferring
        foods you already eat. An exact optimiser was tested against this on 600 simulated people: it closed every gap
        for 97.1% of them against 96.4%, too small a gain to justify it, so the simpler method is used. Nutrients come from INDB and USDA.
      </p>
    </SoftCard>
  );
}

function Body({ data }: { data: HerSuggestions }) {
  if (data.status === 'life_stage') {
    return (
      <p className="text-plum-soft">
        Suggestions are paused while you're pregnant or breastfeeding: they aim at requirements for women who are not.
        Your doctor's advice, including any supplements, comes first.
      </p>
    );
  }
  if (data.status === 'not_enough_logs') {
    return (
      <p className="text-plum-soft">
        Log meals on at least 3 days to get suggestions. You have {data.logged_days} in this period.
      </p>
    );
  }
  if (data.status === 'no_gap') {
    return <p className="font-semibold text-sage">Your average already meets all three requirements.</p>;
  }
  if (data.status === 'none_fit') {
    return <p className="text-plum-soft">Nothing on the list fits in {data.budget_kcal} kcal. Try a bigger budget.</p>;
  }
  const open = data.gaps.filter((g) => g.gap > 0);
  const closed = open.filter((g) => g.closed);
  return (
    <div>
      <ul className="divide-y divide-petal">
        {data.items.map((item) => (
          <Item key={item.code} item={item} />
        ))}
      </ul>
      <p className={cx('mt-4 text-sm font-semibold', data.status === 'closed' ? 'text-sage' : 'text-marigold')}>
        {data.status === 'closed'
          ? `Together: ${data.added_kcal} kcal a day, and every gap closed.`
          : `Together: ${data.added_kcal} kcal a day. Closes ${closed.length} of ${open.length} gaps; ` +
            `a bigger budget would get closer.`}
      </p>
      <p className="mt-1 text-sm text-plum-soft">
        Your daily gap: {open.map((g) => `${g.label.toLowerCase()} ${amount(g.gap)} ${g.unit}`).join(', ')}.
      </p>
    </div>
  );
}

function Item({ item }: { item: HerSuggestionItem }) {
  const adds = [
    item.iron_mg >= 0.1 && `${item.iron_mg.toFixed(1)} mg iron`,
    item.calcium_mg >= 1 && `${Math.round(item.calcium_mg)} mg calcium`,
    item.folate_ug >= 1 && `${Math.round(item.folate_ug)} µg folate`,
  ].filter(Boolean);
  return (
    <li className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3">
      <div>
        <p className="font-semibold">
          {item.name}
          {item.familiar && (
            <span className="ml-2 rounded-full bg-sage-soft px-2 py-0.5 text-xs font-semibold text-sage">you eat this</span>
          )}
        </p>
        <p className="text-sm text-plum-soft">
          {item.portions > 1 ? `${item.portions} × ${item.portion}` : item.portion} ({item.grams} g) · adds{' '}
          {adds.join(', ')}
        </p>
      </div>
      <span className="text-sm font-semibold whitespace-nowrap">{item.kcal} kcal</span>
    </li>
  );
}
