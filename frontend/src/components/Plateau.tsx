import { Card } from '@/components/ui';
import { formatShort } from '@/lib/dates';
import type { Plateau } from '@/lib/types';

const signed = (kg: number) => `${kg > 0 ? '+' : kg < 0 ? '−' : ''}${Math.abs(kg).toFixed(2)} kg a week`;

/**
 * The plateau check from the last six weeks of weigh-ins (backend app/coach/plateau.py). A stall is only called
 * when the change-point test is fairly sure, which takes about three to four weeks of flat readings: water hides
 * fat loss for shorter spells. It never changes calories; the weekly re-plan already uses the same weigh-ins.
 */
export function PlateauCard({ plateau, compact = false }: { plateau: Plateau; compact?: boolean }) {
  const sure = Math.round(plateau.probability * 100);
  if (!plateau.stalled) {
    if (compact) return null;
    return (
      <Card title="Plateau check">
        <p className="text-[15px]">
          No stall. Since {formatShort(plateau.since)} you have been changing by about{' '}
          <strong>{signed(plateau.slope_kg_per_week)}</strong> (± {plateau.slope_sd.toFixed(2)}).
        </p>
        <p className="mt-2 text-sm text-muted">
          Smarty checks the last six weeks of weigh-ins and only calls a stall when it is fairly sure, so a few flat
          days of water don’t set it off.
        </p>
      </Card>
    );
  }
  return (
    <Card title="Weight loss has stalled" tone="sun">
      <p className="text-[15px]">
        Since about <strong>{formatShort(plateau.since)}</strong> ({plateau.weeks} weeks) your weight has changed by{' '}
        <strong>{signed(plateau.slope_kg_per_week)}</strong>, down from {signed(plateau.before_kg_per_week)} before.
        Smarty is {sure}% sure this is more than water.
      </p>
      {!compact && (
        <>
          <p className="mt-3 text-sm font-bold">Worth checking:</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
            {plateau.checks.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </>
      )}
      <p className="mt-3 text-sm text-night/75">
        Your calories are not cut on top of this: Monday’s re-plan already learns from the same weigh-ins.
      </p>
    </Card>
  );
}
