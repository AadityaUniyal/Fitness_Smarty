import { Plus, Search, X } from 'lucide-react';
import { useEffect, useId, useState } from 'react';
import { api, messageOf } from '@/lib/api';
import { MEAL_LABELS } from '@/lib/format';
import type { Food, Meal } from '@/lib/types';
import { Card, Input, cx } from './ui';

export type MessMeal = 'breakfast' | 'lunch' | 'dinner';
export const MESS_MEALS: MessMeal[] = ['breakfast', 'lunch', 'dinner'];
export interface Dish {
  code: string;
  name: string;
}
export type MessMenu = Record<MessMeal, Dish[]>;

const EMPTY: MessMenu = { breakfast: [], lunch: [], dinner: [] };

// Dishes common in hostel messes, so most days need no typing. Codes are food-table entries.
const QUICK: Record<MessMeal, (Dish & { nonVeg?: boolean })[]> = {
  breakfast: [
    { code: 'BFP045', name: 'Poha' },
    { code: 'BFP043', name: 'Upma' },
    { code: 'ASC097', name: 'Plain paratha' },
    { code: 'ASC098', name: 'Aloo paratha' },
    { code: 'ASC144', name: 'Idli' },
    { code: 'ASC167', name: 'Sambar' },
    { code: 'USDA172688', name: 'Brown bread' },
    { code: 'ASC001', name: 'Chai' },
    { code: 'USDA171265', name: 'Milk' },
    { code: 'USDA173424', name: 'Boiled egg', nonVeg: true },
  ],
  lunch: [],
  dinner: [],
};
const MAIN_QUICK: (Dish & { nonVeg?: boolean })[] = [
  { code: 'ASC096', name: 'Roti' },
  { code: 'ASC113', name: 'Rice' },
  { code: 'BFP134', name: 'Jeera rice' },
  { code: 'ASC155', name: 'Mixed dal' },
  { code: 'ASC151', name: 'Moong dal' },
  { code: 'ASC165', name: 'Rajma' },
  { code: 'ASC162', name: 'Chole' },
  { code: 'ASC167', name: 'Sambar' },
  { code: 'BFP239', name: 'Aloo sabzi' },
  { code: 'ASC171', name: 'Aloo gobi' },
  { code: 'ASC193', name: 'Matar sabzi' },
  { code: 'ASC191', name: 'Matar paneer' },
  { code: 'ASC273', name: 'Raita' },
  { code: 'USDA171284', name: 'Curd' },
  { code: 'ASC240', name: 'Chicken curry', nonVeg: true },
  { code: 'BFP240', name: 'Egg curry', nonVeg: true },
];
QUICK.lunch = MAIN_QUICK;
QUICK.dinner = MAIN_QUICK;

/** Mess menus repeat weekly, so the menu is remembered per weekday on this device. */
function menuKey(day: string): string {
  return `smarty.mess.${new Date(`${day}T00:00:00`).getDay()}`;
}

export function readMenu(day: string): MessMenu {
  try {
    const raw = localStorage.getItem(menuKey(day));
    if (!raw) return EMPTY;
    const parsed = JSON.parse(raw) as Partial<MessMenu>;
    return {
      breakfast: parsed.breakfast ?? [],
      lunch: parsed.lunch ?? [],
      dinner: parsed.dinner ?? [],
    };
  } catch {
    return EMPTY;
  }
}

export function saveMenu(day: string, menu: MessMenu): void {
  try {
    localStorage.setItem(menuKey(day), JSON.stringify(menu));
  } catch {
    // Private mode: the menu just isn't remembered.
  }
}

/** The API's shape: meal -> codes, leaving out meals with nothing ticked (those use the everyday list). */
export function menuCodes(menu: MessMenu): Partial<Record<Meal, string[]>> {
  const out: Partial<Record<Meal, string[]>> = {};
  for (const m of MESS_MEALS) if (menu[m].length) out[m] = menu[m].map((d) => d.code);
  return out;
}

export function MessMenuCard({
  menu,
  onChange,
  veg,
  weekday,
}: {
  menu: MessMenu;
  onChange: (menu: MessMenu) => void;
  veg: boolean;
  weekday: string;
}) {
  function toggle(meal: MessMeal, dish: Dish) {
    const has = menu[meal].some((d) => d.code === dish.code);
    const next = has ? menu[meal].filter((d) => d.code !== dish.code) : [...menu[meal], dish].slice(0, 12);
    onChange({ ...menu, [meal]: next });
  }
  return (
    <Card title="What's in the mess today?">
      <p className="text-sm text-muted">
        Tick what's served. Smarty picks how much of each to take, and suggests curd, milk, peanuts or eggs from outside
        only if the mess food can't reach your protein. Leave a meal empty if you don't eat it at the mess. Remembered
        for {weekday}s.
      </p>
      <div className="mt-4 space-y-5">
        {MESS_MEALS.map((meal) => (
          <MealPicker
            key={meal}
            meal={meal}
            picked={menu[meal]}
            quick={QUICK[meal].filter((d) => !(veg && d.nonVeg))}
            onToggle={(d) => toggle(meal, d)}
          />
        ))}
      </div>
    </Card>
  );
}

function MealPicker({
  meal,
  picked,
  quick,
  onToggle,
}: {
  meal: MessMeal;
  picked: Dish[];
  quick: Dish[];
  onToggle: (dish: Dish) => void;
}) {
  const inputId = useId();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Food[]>([]);
  const [error, setError] = useState<string | null>(null);
  const pickedCodes = new Set(picked.map((d) => d.code));
  const extras = picked.filter((d) => !quick.some((q) => q.code === d.code));

  useEffect(() => {
    const text = query.trim();
    if (text.length < 2) {
      setResults([]);
      return;
    }
    let current = true;
    const timer = setTimeout(() => {
      api.searchFoods(text, 6).then(
        (foods) => current && (setResults(foods), setError(null)),
        (err) => current && setError(messageOf(err)),
      );
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query]);

  return (
    <fieldset>
      <legend className="text-sm font-bold">{MEAL_LABELS[meal]}</legend>
      <div className="mt-2 flex flex-wrap gap-2">
        {[...quick, ...extras].map((d) => {
          const on = pickedCodes.has(d.code);
          return (
            <button
              key={d.code}
              type="button"
              aria-pressed={on}
              onClick={() => onToggle(d)}
              className={cx(
                'inline-flex items-center gap-1 rounded-full border px-3 py-1 text-sm font-semibold transition-colors',
                on ? 'border-lime bg-lime text-night' : 'border-line bg-raised text-fg hover:border-fg/40',
              )}
            >
              {on ? <X className="size-3.5" aria-hidden /> : <Plus className="size-3.5" aria-hidden />}
              {d.name}
            </button>
          );
        })}
      </div>
      <label htmlFor={inputId} className="sr-only">
        Search for another {MEAL_LABELS[meal].toLowerCase()} dish
      </label>
      <div className="relative mt-2 max-w-sm">
        <Search className="pointer-events-none absolute top-3 left-3 size-4 text-muted" aria-hidden />
        <Input
          id={inputId}
          className="pl-9"
          placeholder="Something else? e.g. kadhi"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
      {error && <p className="mt-1 text-sm text-tomato-deep">{error}</p>}
      {results.length > 0 && (
        <ul className="mt-1 max-w-sm divide-y divide-fg/10 rounded-xl border border-line bg-surface">
          {results.map((f) => (
            <li key={f.code}>
              <button
                type="button"
                className="w-full px-3 py-2 text-left text-sm hover:bg-raised disabled:opacity-50"
                disabled={f.quality_flags.length > 0}
                onClick={() => {
                  if (!pickedCodes.has(f.code)) onToggle({ code: f.code, name: f.name });
                  setQuery('');
                }}
              >
                {f.name}
                {f.quality_flags.length > 0 && <span className="text-muted"> · nutrient data looks wrong</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  );
}
