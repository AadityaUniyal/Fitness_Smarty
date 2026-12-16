import type { ReactNode } from 'react';

export interface RingSpec {
  key: string;
  label: string;
  value: number;
  goal: number;
  unit: string;
  color: string;
  /** Going over the goal is a problem (calories), not a bonus (protein, training). */
  overIsBad?: boolean;
}

const TRACK_OPACITY = 0.22;

/**
 * Concentric progress rings on a dark face, one per daily goal. A ring closes at 100%; past that it keeps
 * going round (a second lap), or turns tomato red when going over is bad.
 */
export function ActivityRings({ rings, size = 220, children }: { rings: RingSpec[]; size?: number; children?: ReactNode }) {
  const stroke = Math.round(size * 0.085);
  const gap = Math.round(stroke * 0.22);
  const centre = size / 2;
  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row">
      <div
        className="relative shrink-0 rounded-[28%] border-2 border-ink bg-ink p-3 shadow-pop"
        style={{ width: size + 24, height: size + 24 }}
      >
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden>
          {rings.map((ring, i) => {
            const r = centre - stroke / 2 - i * (stroke + gap);
            const circumference = 2 * Math.PI * r;
            const share = ring.goal > 0 ? ring.value / ring.goal : 0;
            const over = share > 1;
            const color = over && ring.overIsBad ? '#ff4d3d' : ring.color;
            const shown = Math.min(share, ring.overIsBad ? 1 : 2);
            const lap = Math.min(shown, 1);
            return (
              <g key={ring.key} transform={`rotate(-90 ${centre} ${centre})`}>
                <circle cx={centre} cy={centre} r={r} fill="none" stroke={ring.color} strokeOpacity={TRACK_OPACITY} strokeWidth={stroke} />
                <circle
                  cx={centre}
                  cy={centre}
                  r={r}
                  fill="none"
                  stroke={color}
                  strokeWidth={stroke}
                  strokeLinecap="round"
                  strokeDasharray={circumference}
                  strokeDashoffset={circumference * (1 - lap)}
                  style={{ transition: 'stroke-dashoffset 1s cubic-bezier(0.22, 1, 0.36, 1)' }}
                />
                {shown > 1 && (
                  <circle
                    cx={centre}
                    cy={centre}
                    r={r}
                    fill="none"
                    stroke={color}
                    strokeWidth={stroke}
                    strokeLinecap="round"
                    strokeDasharray={circumference}
                    strokeDashoffset={circumference * (2 - shown)}
                    style={{ filter: 'drop-shadow(0 0 2px rgba(0,0,0,0.6))' }}
                  />
                )}
              </g>
            );
          })}
        </svg>
        {children && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center text-paper">{children}</div>
        )}
      </div>
      <ul className="w-full flex-1 space-y-3" aria-label="Today's goals">
        {rings.map((ring) => {
          const share = ring.goal > 0 ? Math.round((ring.value / ring.goal) * 100) : 0;
          return (
            <li key={ring.key} className="flex items-center gap-3">
              <span className="size-4 shrink-0 rounded-full border-2 border-ink" style={{ background: ring.color }} aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-extrabold uppercase tracking-wide">{ring.label}</p>
                <p className="text-[15px] tabular-nums">
                  <span className="text-xl font-extrabold">{Math.round(ring.value).toLocaleString('en-IN')}</span>
                  <span className="font-semibold text-ink-soft">
                    {' '}
                    / {Math.round(ring.goal).toLocaleString('en-IN')} {ring.unit}
                  </span>
                </p>
              </div>
              <span
                className={`shrink-0 text-sm font-extrabold tabular-nums ${share > 100 && ring.overIsBad ? 'text-tomato-deep' : ''}`}
                aria-label={`${ring.label}: ${share}% of goal`}
              >
                {share}%
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
