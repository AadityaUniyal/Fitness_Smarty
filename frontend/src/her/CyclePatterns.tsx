import { AlertCircle, Sparkles } from 'lucide-react';
import { findPatterns, GROUP_LABELS, MIN_CYCLES } from './cycle/patterns';
import { regularityNotes } from './cycle/regularity';
import type { VaultData } from './cycle/vault';
import { SoftCard } from './parts';

/** What your own check-ins show, and any note about cycle length. All worked out in this browser. */
export function CyclePatterns({ data, today }: { data: VaultData; today: string }) {
  if (data.settings.hormonal) {
    return (
      <SoftCard>
        <h2 className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] text-muted uppercase">
          <Sparkles className="size-4 text-moon" aria-hidden /> Your patterns
        </h2>
        <p className="mt-3 leading-relaxed text-muted">
          Paused while you use hormonal contraception. Your check-ins are still saved, and patterns pick up again if you
          switch the setting off.
        </p>
      </SoftCard>
    );
  }
  const notes = regularityNotes(
    data.periods.map((p) => p.start),
    today,
  );
  const p = findPatterns(data.periods, data.days);
  return (
    <>
      {notes.length > 0 && (
        <SoftCard tone="marigold">
          <h2 className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] text-marigold uppercase">
            <AlertCircle className="size-4" aria-hidden /> Worth a look
          </h2>
          <ul className="mt-3 space-y-2 text-[15px] leading-relaxed">
            {notes.map((n) => (
              <li key={n.kind}>{n.text}</li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted">
            Based on FIGO's 2018 definitions for adults. A missed log can look like a long cycle; this is a prompt, not
            a diagnosis.
          </p>
        </SoftCard>
      )}

      <SoftCard>
        <h2 className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] text-muted uppercase">
          <Sparkles className="size-4 text-moon" aria-hidden /> Your patterns
        </h2>
        {!p.ready ? (
          <>
            <p className="mt-3 leading-relaxed">
              {p.loggedDays === 0
                ? 'Check in on a few days each cycle and Sakhi will look for your own patterns: when your energy dips, which symptoms come back.'
                : `${p.loggedDays} check-in${p.loggedDays === 1 ? '' : 's'} across ${p.cycles} cycle${p.cycles === 1 ? '' : 's'} so far.`}
            </p>
            <p className="mt-2 text-sm text-muted">
              Patterns appear once your check-ins cover {MIN_CYCLES} cycles, so one odd month can't pass for a pattern.
            </p>
          </>
        ) : (
          <>
            {p.insights.length ? (
              <ul className="mt-3 space-y-2 leading-relaxed">
                {p.insights.map((line) => (
                  <li key={line} className="flex gap-2">
                    <span className="mt-2 size-1.5 shrink-0 rounded-full bg-moon" aria-hidden />
                    {line}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 leading-relaxed">
                No clear pattern yet across {p.cycles} cycles: your energy and symptoms look much the same through the
                month. That's a real result, not a gap.
              </p>
            )}
            {p.energy.length > 0 && (
              <div className="mt-5 space-y-3" aria-label="Average energy by part of the cycle">
                {p.energy.map((e) => (
                  <div key={e.group}>
                    <div className="flex justify-between text-sm">
                      <span className="font-semibold first-letter:uppercase">{GROUP_LABELS[e.group]}</span>
                      <span className="text-muted tabular-nums">
                        {e.average} / 5 · {e.days} check-in{e.days === 1 ? '' : 's'}
                      </span>
                    </div>
                    <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-fg/10" aria-hidden>
                      <div
                        className="bar-fill h-full rounded-full bg-moon"
                        style={{ width: `${(e.average / 5) * 100}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </SoftCard>
    </>
  );
}
