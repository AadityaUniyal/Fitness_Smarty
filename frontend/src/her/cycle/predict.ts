// When the next period is likely to start, from the period start dates a person logged. Runs in the browser.
//
// Model: one person's cycle lengths are Normal(μ, σ²) with her own μ and σ, unknown. A Normal-Inverse-Gamma
// prior on (μ, σ²) is updated with her logged cycles; the next cycle's length then follows a Student-t
// distribution (the posterior predictive), which gives a best guess and honest ranges. With no cycles logged
// the ranges are wide and come from the prior; each logged cycle narrows them towards her own pattern.
//
// The prior comes from Bull et al. 2019, "Real-world menstrual cycle characteristics of more than 600,000
// menstrual cycles", npj Digital Medicine 2:83, Table 2 (612,613 ovulatory cycles from 124,646 app users aged
// 18-45 in Sweden, the UK and the US; PCOS was an exclusion). All cycles: length 29.3 ± 5.2 days (mean ± SD);
// per-user cycle length variation, defined there as the SD of one user's cycle lengths, 2.6 ± 2.5 days.
// That population is not Indian and only ovulatory cycles were counted, so the prior is a starting point that
// a person's own logs quickly outweigh, not a norm.
//
// No imports, so the offline evaluation (eval/run_cycle_eval.ts) runs this exact file under Node.

export const POPULATION = {
  meanLength: 29.3, // days, all cycles
  sdLength: 5.2, // days, all cycles (between and within people together)
  withinSdMean: 2.6, // days, mean of per-person SDs
  withinSdSd: 2.5, // days, SD of per-person SDs
};

// E[σ²] across people = mean² + variance of the per-person SDs.
const WITHIN_VARIANCE = POPULATION.withinSdMean ** 2 + POPULATION.withinSdSd ** 2; // ≈ 13.0 days²
// Law of total variance: total = between-person variance of μ + average within-person variance.
const BETWEEN_VARIANCE = POPULATION.sdLength ** 2 - WITHIN_VARIANCE; // ≈ 14.0 days², SD ≈ 3.75

export interface Prior {
  mu0: number;
  kappa0: number; // prior weight on mu0, in cycles: Var(μ | σ²) = σ² / κ0
  alpha0: number;
  beta0: number; // σ² ~ InvGamma(α0, β0), E[σ²] = β0 / (α0 - 1)
}

/** σ² ~ InvGamma(α0, β0) chosen so that σ itself has the mean and SD Bull et al. report for per-user SDs
 * (2.6 and 2.5 days): E[σ] = √β0·Γ(α0 − ½)/Γ(α0) and E[σ²] = β0/(α0 − 1), solved numerically with SciPy.
 * (A first version matched only E[σ²] with α0 = 2; on the dev split its ranges were too wide for the many
 * regular cycles, because a few very irregular people dominate E[σ²].) */
export const PRIOR: Prior = {
  mu0: POPULATION.meanLength,
  kappa0: WITHIN_VARIANCE / BETWEEN_VARIANCE, // ≈ 0.93, so σ²/κ0 ≈ the between-person variance
  alpha0: 1.3172595102390559,
  beta0: 4.127546228210117, // E[σ²] = β0 / (α0 - 1) = WITHIN_VARIANCE as well
};

/** Cycles outside this range are probably a missed or an extra log, not a real cycle; they aren't learnt from.
 * Bull et al. found under 1% of cycles over 50 days; cycles under 15 days are rare enough to doubt as well. */
export const PLAUSIBLE_CYCLE = { min: 15, max: 50 };
/** Only the most recent cycles count, since cycle length drifts with age (Bull et al.: -0.18 days per year). */
export const MAX_CYCLES_USED = 12;

export interface Interval {
  low: number;
  high: number;
}

export interface LengthForecast {
  mean: number; // expected length of the next cycle, days
  p50: Interval; // central 50% range, days
  p80: Interval; // central 80% range, days
  used: number; // cycles learnt from
  excluded: number[]; // implausible cycle lengths that were skipped
}

export interface Predictive {
  mean: number; // location of the Student-t, days
  scale: number; // its scale, days
  dof: number; // its degrees of freedom
}

/** Conjugate update of the prior with cycle lengths; returns the Student-t posterior predictive. */
export function posteriorPredictive(lengths: number[], prior: Prior = PRIOR): Predictive {
  const n = lengths.length;
  const { mu0, kappa0, alpha0, beta0 } = prior;
  const mean = n ? lengths.reduce((a, b) => a + b, 0) / n : 0;
  const ss = lengths.reduce((a, l) => a + (l - mean) ** 2, 0);
  const kappaN = kappa0 + n;
  const muN = (kappa0 * mu0 + n * mean) / kappaN;
  const alphaN = alpha0 + n / 2;
  const betaN = beta0 + ss / 2 + (kappa0 * n * (mean - mu0) ** 2) / (2 * kappaN);
  return { mean: muN, scale: Math.sqrt((betaN * (kappaN + 1)) / (alphaN * kappaN)), dof: 2 * alphaN };
}

/** The forecast for the next cycle length, given past cycle lengths in order (oldest first). */
export function forecastLength(lengths: number[], prior: Prior = PRIOR): LengthForecast {
  const plausible = (l: number) => l >= PLAUSIBLE_CYCLE.min && l <= PLAUSIBLE_CYCLE.max;
  const usable = lengths.filter(plausible).slice(-MAX_CYCLES_USED);
  const { mean, scale, dof } = posteriorPredictive(usable, prior);
  const t50 = studentTQuantile(0.75, dof) * scale;
  const t80 = studentTQuantile(0.9, dof) * scale;
  return {
    mean,
    p50: { low: mean - t50, high: mean + t50 },
    p80: { low: mean - t80, high: mean + t80 },
    used: usable.length,
    excluded: lengths.filter((l) => !plausible(l)),
  };
}

/** The whole-day range for a forecast range. Cycle lengths are whole days, and a whole day k stands for the
 * continuous span k - 0.5 to k + 0.5, so the ends move half a day inwards before rounding (a continuity
 * correction); plain rounding would make an "80%" range hold about 89% (found on the dev split). */
export function dayRange(interval: Interval): { low: number; high: number } {
  const low = Math.round(interval.low + 0.5);
  const high = Math.max(low, Math.round(interval.high - 0.5));
  return { low, high };
}

// ── Baselines the model is compared with ─────────────────────────────────────────────────────────
/** The textbook 28 days. */
export function baselineFixed(): number {
  return 28;
}

/** The last cycle again (28 days if none). */
export function baselineLast(lengths: number[]): number {
  return lengths.length ? lengths[lengths.length - 1] : 28;
}

/** The mean of the last three cycles (fewer if fewer are logged; 28 days if none). */
export function baselineMean3(lengths: number[]): number {
  const last = lengths.slice(-3);
  return last.length ? last.reduce((a, b) => a + b, 0) / last.length : 28;
}

// ── Dates ──────────────────────────────────────────────────────────────────────────────────────
const DAY_MS = 86_400_000;

function dayNumber(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number);
  return Math.round(Date.UTC(y, m - 1, d) / DAY_MS);
}

function isoFromDay(day: number): string {
  return new Date(day * DAY_MS).toISOString().slice(0, 10);
}

export function addDaysIso(iso: string, days: number): string {
  return isoFromDay(dayNumber(iso) + days);
}

export function daysBetween(from: string, to: string): number {
  return dayNumber(to) - dayNumber(from);
}

/** Cycle lengths between consecutive period starts (dates in any order). */
export function cycleLengths(starts: string[]): number[] {
  const days = [...starts].sort().map(dayNumber);
  return days.slice(1).map((d, i) => d - days[i]);
}

export interface NextPeriod {
  lastStart: string;
  likely: string; // best single day
  p50: { from: string; to: string };
  p80: { from: string; to: string };
  forecast: LengthForecast;
  basis: 'population' | 'personal'; // personal once two or more of her own cycles are used
}

export function predictNextPeriod(starts: string[]): NextPeriod | null {
  if (!starts.length) return null;
  const lastStart = [...starts].sort().at(-1)!;
  const forecast = forecastLength(cycleLengths(starts));
  const day = (length: number) => addDaysIso(lastStart, length);
  const p50 = dayRange(forecast.p50);
  const p80 = dayRange(forecast.p80);
  return {
    lastStart,
    likely: day(Math.round(forecast.mean)),
    p50: { from: day(p50.low), to: day(p50.high) },
    p80: { from: day(p80.low), to: day(p80.high) },
    forecast,
    basis: forecast.used >= 2 ? 'personal' : 'population',
  };
}

// ── Student-t quantiles (no stats library in the browser bundle) ───────────────────────────────────
function logGamma(x: number): number {
  // Lanczos approximation (g = 7, n = 9), accurate to about 15 significant digits for x > 0.
  const c = [
    0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059,
    12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7,
  ];
  if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - logGamma(1 - x);
  x -= 1;
  let a = c[0];
  const t = x + 7.5;
  for (let i = 1; i < 9; i++) a += c[i] / (x + i);
  return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
}

/** Continued fraction for the regularised incomplete beta function (modified Lentz's method). */
function betaContinuedFraction(a: number, b: number, x: number): number {
  const tiny = 1e-300;
  let c = 1;
  let d = 1 - ((a + b) * x) / (a + 1);
  if (Math.abs(d) < tiny) d = tiny;
  d = 1 / d;
  let h = d;
  for (let m = 1; m <= 300; m++) {
    const m2 = 2 * m;
    let aa = (m * (b - m) * x) / ((a + m2 - 1) * (a + m2));
    d = 1 + aa * d;
    if (Math.abs(d) < tiny) d = tiny;
    c = 1 + aa / c;
    if (Math.abs(c) < tiny) c = tiny;
    d = 1 / d;
    h *= d * c;
    aa = (-(a + m) * (a + b + m) * x) / ((a + m2) * (a + m2 + 1));
    d = 1 + aa * d;
    if (Math.abs(d) < tiny) d = tiny;
    c = 1 + aa / c;
    if (Math.abs(c) < tiny) c = tiny;
    d = 1 / d;
    const delta = d * c;
    h *= delta;
    if (Math.abs(delta - 1) < 1e-14) break;
  }
  return h;
}

export function regularizedBeta(x: number, a: number, b: number): number {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  const front = Math.exp(logGamma(a + b) - logGamma(a) - logGamma(b) + a * Math.log(x) + b * Math.log(1 - x));
  return x < (a + 1) / (a + b + 2)
    ? (front * betaContinuedFraction(a, b, x)) / a
    : 1 - (front * betaContinuedFraction(b, a, 1 - x)) / b;
}

export function studentTCdf(t: number, dof: number): number {
  const tail = 0.5 * regularizedBeta(dof / (dof + t * t), dof / 2, 0.5);
  return t >= 0 ? 1 - tail : tail;
}

/** The p-quantile of Student's t with `dof` degrees of freedom, by bisection on the CDF. */
export function studentTQuantile(p: number, dof: number): number {
  if (p === 0.5) return 0;
  if (p < 0.5) return -studentTQuantile(1 - p, dof);
  let low = 0;
  let high = 1;
  while (studentTCdf(high, dof) < p) high *= 2;
  for (let i = 0; i < 100; i++) {
    const mid = (low + high) / 2;
    if (studentTCdf(mid, dof) < p) low = mid;
    else high = mid;
  }
  return (low + high) / 2;
}
