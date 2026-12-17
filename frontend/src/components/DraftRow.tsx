import { X } from 'lucide-react';
import { useId, useState } from 'react';
import {
  confidenceWarning,
  itemNutrients,
  withFood,
  withGrams,
  type CustomFood,
  type DraftItem,
} from '@/lib/draft';
import { kcal, num, sourceLabel } from '@/lib/format';
import { FoodPicker } from './FoodPicker';
import { Badge, Button, Input, Warning } from './ui';

interface Props {
  item: DraftItem;
  onChange: (item: DraftItem) => void;
  onRemove: () => void;
  /** Stagger for the pop-in animation when a parsed meal appears. */
  delayMs?: number;
}

export function DraftRow({ item, onChange, onRemove, delayMs = 0 }: Props) {
  const id = useId();
  const [picking, setPicking] = useState(!item.food && !item.text);
  const nutrients = itemNutrients(item);
  const warning = confidenceWarning(item);
  const unresolved = !item.food && !item.custom;

  const setCustom = (patch: Partial<CustomFood>) =>
    onChange({ ...item, custom: { ...(item.custom ?? { name: '', kcal: '', protein_g: '' }), ...patch } });

  // AI reads explain themselves in their first note ("AI read this as…", "From your photo…").
  const fromPhoto = item.notes[0]?.startsWith('From your photo') ?? false;
  const fromAI = fromPhoto || (item.notes[0]?.startsWith('AI read this') ?? false);

  return (
    <li
      className="animate-pop-in rounded-2xl border border-line bg-surface p-4 shadow-lift"
      style={{ animationDelay: `${delayMs}ms` }}
    >
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          {item.text && (
            <p className="text-sm text-muted">
              {fromPhoto ? 'Seen in your photo' : 'You wrote'} “{item.text}”
            </p>
          )}
          {item.food ? (
            <p className="mt-0.5 font-extrabold">
              {item.food.name} <Badge>{sourceLabel(item.food.source)}</Badge>
            </p>
          ) : item.custom ? (
            <p className="mt-0.5 font-extrabold">Your own food</p>
          ) : (
            <p className="mt-0.5 font-extrabold">
              {item.text ? 'Not found in the food database' : 'Add a food'}
            </p>
          )}
        </div>
        <p className="shrink-0 pt-0.5 text-lg font-extrabold tabular-nums">
          {unresolved ? '–' : kcal(nutrients.kcal)}
        </p>
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Remove ${item.food?.name ?? item.text ?? 'item'}`}
          className="-mt-1 -mr-2 rounded-lg p-2 text-muted hover:bg-fg/5 hover:text-fg"
        >
          <X className="size-4" aria-hidden />
        </button>
      </div>

      {item.food && (
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="flex items-center gap-2">
            <label htmlFor={`${id}-grams`} className="text-sm font-bold">
              Amount
            </label>
            <Input
              id={`${id}-grams`}
              type="number"
              inputMode="decimal"
              min={1}
              className="w-24 py-1.5"
              value={item.grams || ''}
              onChange={(e) => onChange(withGrams(item, Math.round(Number(e.target.value) || 0)))}
            />
            <span className="text-sm text-fg">g</span>
          </div>
          {item.notes.length > 0 && (
            <p className="text-sm text-muted">
              {fromAI ? '' : 'Read as '}
              {item.notes.join(' ').replace(/ x /g, ' × ')}
            </p>
          )}
          {!picking && (
            <button
              type="button"
              className="text-sm font-bold underline underline-offset-2"
              onClick={() => setPicking(true)}
            >
              Not the right food?
            </button>
          )}
        </div>
      )}

      {(warning || (item.food?.quality_notes.length ?? 0) > 0) && (
        <div className="mt-2 space-y-1.5">
          {warning && <Warning>{warning}</Warning>}
          {item.food?.quality_notes.map((note) => (
            <Warning key={note}>
              <strong className="font-bold">Data warning:</strong> {note}
            </Warning>
          ))}
        </div>
      )}

      {unresolved && !picking && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => setPicking(true)}>
            Search foods
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setCustom({ name: item.text })}>
            Enter it myself
          </Button>
        </div>
      )}

      {item.custom && (
        <div className="mt-3 grid gap-3 sm:grid-cols-4">
          <div className="sm:col-span-2">
            <label htmlFor={`${id}-name`} className="block text-sm font-bold">
              Name
            </label>
            <Input
              id={`${id}-name`}
              className="mt-1 py-1.5"
              maxLength={255}
              value={item.custom.name}
              onChange={(e) => setCustom({ name: e.target.value })}
            />
          </div>
          <div>
            <label htmlFor={`${id}-kcal`} className="block text-sm font-bold">
              Calories (total)
            </label>
            <Input
              id={`${id}-kcal`}
              type="number"
              inputMode="decimal"
              className="mt-1 py-1.5"
              value={item.custom.kcal}
              onChange={(e) => setCustom({ kcal: e.target.value })}
            />
          </div>
          <div>
            <label htmlFor={`${id}-protein`} className="block text-sm font-bold">
              Protein (g)
            </label>
            <Input
              id={`${id}-protein`}
              type="number"
              inputMode="decimal"
              className="mt-1 py-1.5"
              placeholder="Optional"
              value={item.custom.protein_g}
              onChange={(e) => setCustom({ protein_g: e.target.value })}
            />
          </div>
          <p className="text-sm text-muted sm:col-span-4">
            Check the packet or the restaurant’s menu. Weight is saved as {num(item.grams)} g;{' '}
            <button
              type="button"
              className="font-bold underline underline-offset-2"
              onClick={() => {
                onChange({ ...item, custom: null });
                setPicking(true);
              }}
            >
              search the database instead
            </button>
            .
          </p>
        </div>
      )}

      {picking && (
        <FoodPicker
          initialQuery={item.food ? '' : item.text}
          alternatives={item.alternatives}
          onPick={(food) => {
            onChange(withFood(item, food));
            setPicking(false);
          }}
          onCancel={() => setPicking(false)}
        />
      )}
    </li>
  );
}
