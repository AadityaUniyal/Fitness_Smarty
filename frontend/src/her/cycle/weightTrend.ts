// Cycle-adjusted weight trend, computed entirely in the browser from decrypted period dates
// and weigh-ins so cycle phase never leaves the device.
//
// Zero imports so Node (eval/run_cycle_weight_eval.ts) can run this exact file directly.

export interface WeightPointIn {
  measured_on: string; // YYYY-MM-DD
  weight_kg: number;
}

export interface WeightTrendPoint {
  date: string;
  weight_kg: number;
  raw_trend_kg: number;
  adjusted_kg: number;
  adjusted_trend_kg: number;
  luteal_bump: number;
}

export interface CycleWeightTrendResult {
  points: WeightTrendPoint[];
  estimated_water_kg: number;
}

const MS_PER_DAY = 86_400_000;
const EMA_ALPHA = 0.22;
const RIDGE_LAMBDA = 4.0;
const MAX_WATER_KG = 2.5;

function parseDayMs(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

/** Smooth [0, 1] bump peaking in the late luteal phase (~2 days before period start). */
export function lutealBump(dayInCycle: number, cycleLength: number): number {
  if (cycleLength <= 0) return 0;
  // Wrap distance to (cycleLength - 2) on the circle [0, cycleLength)
  const target = cycleLength - 2;
  let diff = (dayInCycle - target) % cycleLength;
  if (diff > cycleLength / 2) diff -= cycleLength;
  if (diff < -cycleLength / 2) diff += cycleLength;
  const width = Math.max(3.0, cycleLength * 0.14);
  return Math.exp(-0.5 * (diff / width) ** 2);
}

function phaseForDay(dayMs: number, periodMs: number[], cycleLength: number): number | null {
  if (periodMs.length === 0) return null;
  // Find latest period start <= dayMs
  let latest: number | null = null;
  for (const p of periodMs) {
    if (p <= dayMs) latest = p;
    else break;
  }
  if (latest !== null) {
    const diffDays = Math.round((dayMs - latest) / MS_PER_DAY);
    if (diffDays <= cycleLength + 14) return diffDays;
    return null;
  }
  // Before the first logged period: project back at most one cycle
  const first = periodMs[0];
  const backDays = Math.round((first - dayMs) / MS_PER_DAY);
  if (backDays <= cycleLength) return cycleLength - backDays;
  return null;
}

/** Fit a non-negative late-luteal water amplitude `beta >= 0` on detrended residuals, then run EMA. */
export function cycleAdjustedTrend(
  weights: WeightPointIn[],
  periodStarts: string[],
  cycleLength = 29.3,
): CycleWeightTrendResult {
  const sorted = [...weights].sort((a, b) => a.measured_on.localeCompare(b.measured_on));
  if (sorted.length === 0) return { points: [], estimated_water_kg: 0 };

  const periodMs = [...periodStarts]
    .sort((a, b) => a.localeCompare(b))
    .map(parseDayMs);

  const dayMsList = sorted.map((w) => parseDayMs(w.measured_on));
  const bumps = dayMsList.map((ms) => {
    const d = phaseForDay(ms, periodMs, cycleLength);
    return d === null ? 0 : lutealBump(d, cycleLength);
  });

  // First pass: linear regression of weight on time (days) to detrend before estimating water bump.
  const t0 = dayMsList[0];
  const ts = dayMsList.map((ms) => (ms - t0) / MS_PER_DAY);
  const ys = sorted.map((w) => w.weight_kg);
  const n = ys.length;
  const meanT = ts.reduce((a, b) => a + b, 0) / n;
  const meanY = ys.reduce((a, b) => a + b, 0) / n;
  let numT = 0;
  let denT = 0;
  for (let i = 0; i < n; i++) {
    numT += (ts[i] - meanT) * (ys[i] - meanY);
    denT += (ts[i] - meanT) ** 2;
  }
  const slope = denT > 0 ? numT / denT : 0;
  const intercept = meanY - slope * meanT;
  const residuals = ys.map((y, i) => y - (intercept + slope * ts[i]));

  // Ridge-regularized non-negative projection onto centered bumps
  const meanB = bumps.reduce((a, b) => a + b, 0) / n;
  let numB = 0;
  let denB = RIDGE_LAMBDA;
  for (let i = 0; i < n; i++) {
    const bc = bumps[i] - meanB;
    numB += bc * residuals[i];
    denB += bc * bc;
  }
  const beta = Math.min(MAX_WATER_KG, Math.max(0, numB / denB));

  let rawEma = ys[0];
  let adjEma = ys[0] - beta * bumps[0];
  const points: WeightTrendPoint[] = [];

  for (let i = 0; i < n; i++) {
    const adj = ys[i] - beta * bumps[i];
    if (i > 0) {
      rawEma = EMA_ALPHA * ys[i] + (1 - EMA_ALPHA) * rawEma;
      adjEma = EMA_ALPHA * adj + (1 - EMA_ALPHA) * adjEma;
    }
    points.push({
      date: sorted[i].measured_on,
      weight_kg: Number(ys[i].toFixed(2)),
      raw_trend_kg: Number(rawEma.toFixed(2)),
      adjusted_kg: Number(adj.toFixed(2)),
      adjusted_trend_kg: Number(adjEma.toFixed(2)),
      luteal_bump: Number(bumps[i].toFixed(3)),
    });
  }

  return {
    points,
    estimated_water_kg: Number(beta.toFixed(2)),
  };
}
