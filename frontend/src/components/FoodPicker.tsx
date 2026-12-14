import { AlertTriangle, Search } from 'lucide-react';
import { useEffect, useId, useState } from 'react';
import { api, messageOf } from '@/lib/api';
import { num, sourceLabel } from '@/lib/format';
import type { Food } from '@/lib/types';
import { Button, Input } from './ui';

interface Props {
  initialQuery: string;
  alternatives: Food[];
  onPick: (food: Food) => void;
  onCancel: () => void;
}

export function FoodPicker({ initialQuery, alternatives, onPick, onCancel }: Props) {
  const inputId = useId();
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState<Food[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const text = query.trim();
    if (text.length < 2) {
      setResults(null);
      setLoading(false);
      return;
    }
    let current = true;
    setLoading(true);
    const timer = setTimeout(() => {
      api
        .searchFoods(text)
        .then(
          (foods) => {
            if (!current) return;
            setResults(foods);
            setError(null);
          },
          (err) => current && setError(messageOf(err)),
        )
        .finally(() => current && setLoading(false));
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query]);

  const list = results ?? alternatives;
  const heading = results ? 'Matching foods' : alternatives.length ? 'Other close matches' : null;

  return (
    <div className="mt-3 rounded-lg border border-stone-200 bg-stone-50 p-3">
      <label htmlFor={inputId} className="block text-sm font-medium text-stone-800">
        Search the food database
      </label>
      <div className="relative mt-1.5">
        <Search className="pointer-events-none absolute top-3 left-3 size-4 text-stone-400" aria-hidden />
        <Input
          id={inputId}
          autoFocus
          className="pl-9"
          placeholder="e.g. paneer bhurji"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
      {heading && <p className="mt-3 text-sm font-medium text-stone-600">{loading ? 'Searching…' : heading}</p>}
      {results && results.length === 0 && !loading && (
        <p className="mt-2 text-sm text-stone-600">No foods match. Try another spelling, or enter it yourself.</p>
      )}
      {list.length > 0 && (
        <ul className="mt-2 max-h-72 divide-y divide-stone-200 overflow-y-auto rounded-lg border border-stone-200 bg-white">
          {list.map((food) => (
            <li key={food.code}>
              <button
                type="button"
                onClick={() => onPick(food)}
                className="flex w-full items-start justify-between gap-3 px-3 py-2.5 text-left hover:bg-teal-50"
              >
                <span className="min-w-0">
                  <span className="block text-[15px] text-stone-900">{food.name}</span>
                  <span className="block text-sm text-stone-500">
                    {num(food.kcal_100g)} kcal per 100 g
                    {food.serving_unit && food.serving_g ? ` · 1 ${food.serving_unit} ≈ ${num(food.serving_g)} g` : ''}
                    {` · ${sourceLabel(food.source)}`}
                  </span>
                </span>
                {food.quality_flags.length > 0 && (
                  <AlertTriangle className="mt-1 size-4 shrink-0 text-amber-600" aria-label="Has a data warning" />
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
      <Button variant="ghost" size="sm" className="mt-2" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  );
}
