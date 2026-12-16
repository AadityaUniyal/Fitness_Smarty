// Offline evaluation of Sakhi's next-period predictor against simple baselines, on simulated cycle histories.
//
//   node --experimental-strip-types eval/run_cycle_eval.ts --split dev     # as often as needed
//   node --experimental-strip-types eval/run_cycle_eval.ts --split fresh   # once, after SHIP_RULE is fixed
//
// It imports the exact predictor the browser runs (src/her/cycle/predict.ts).
//
// Simulated people. Each person has her own mean cycle length μ ~ Normal(29.3, 3.75²) and her own cycle-to-cycle
// SD σ ~ Gamma with mean 2.6 and SD 2.5 (floored at 0.5 days). Those match Bull et al. 2019, Table 2: all
// cycles 29.3 ± 5.2 days, per-user SD 2.6 ± 2.5 days; 3.75 is the between-person SD that the law of total
// variance leaves (√(5.2² − 2.6² − 2.5²)). The paper gives no shape for these distributions; Normal and Gamma
// are assumptions. Each person has 13 cycles; after each logged start the next start is predicted.
//
// Scenarios (only "main" matches the model's assumptions, and its population is the model's prior, so it
// favours the Bayesian predictor by construction; the others are stress tests with assumed magnitudes):
//   main     cycle lengths Normal around the person's μ
//   heavy    Student-t (3 dof) noise scaled to the same SD: occasional much longer or shorter cycles
//   missed   each period start in the history (except the first and the latest) is unlogged with probability 5%,
//            so the person's history shows a doubled cycle
//   drift    the person's μ moves linearly by d ~ Uniform(−4, 4) days across the 13 cycles
import { createHash } from 'node:crypto';
import { execSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { baselineFixed, baselineLast, baselineMean3, dayRange, forecastLength } from '../src/her/cycle/predict.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const PREDICTOR = join(HERE, '..', 'src', 'her', 'cycle', 'predict.ts');

const SEEDS = { dev: 1_000, fresh: 90_000 }; // first seed of each split; the splits never overlap
const PEOPLE = 2_000; // per scenario
const CYCLES = 13;
const BOOTSTRAP = 2_000;
const SCENARIOS = ['main', 'heavy', 'missed', 'drift'] as const;
type Scenario = (typeof SCENARIOS)[number];
const METHODS = ['bayes', 'mean3', 'last', 'fixed28'] as const;
type Method = (typeof METHODS)[number];

// Written before the fresh run and not changed after it.
const SHIP_RULE = `Ship the Bayesian predictor, with its ranges, only if on the fresh split:
  1. main scenario: its mean absolute error (predictions after 1-12 logged cycles) is not higher than the
     mean-of-last-3 baseline's by more than 0.25 days: the upper end of the 95% bootstrap CI of
     (Bayes - mean3), resampling people, is at most +0.25 days;
  2. main scenario: its 80% range contains the actual start for 75-85% of predictions made after 3 or more
     logged cycles;
  3. heavy, missed and drift scenarios: condition 1 holds in each.
Otherwise ship the mean of the last 3 cycles as a single date, without ranges.`;

// ── Random numbers (seeded, reproducible) ────────────────────────────────────────────────────────
function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Rng = () => number;

function normal(rng: Rng): number {
  const u = 1 - rng();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rng());
}

/** Marsaglia and Tsang's method (shape ≥ 1). */
function gamma(rng: Rng, shape: number, scale: number): number {
  const d = shape - 1 / 3;
  const c = 1 / Math.sqrt(9 * d);
  for (;;) {
    let x: number;
    let v: number;
    do {
      x = normal(rng);
      v = 1 + c * x;
    } while (v <= 0);
    v = v ** 3;
    const u = rng();
    if (Math.log(u) < 0.5 * x * x + d - d * v + d * Math.log(v)) return d * v * scale;
  }
}

function studentT3(rng: Rng): number {
  const chi2 = normal(rng) ** 2 + normal(rng) ** 2 + normal(rng) ** 2;
  return (normal(rng) / Math.sqrt(chi2 / 3)) * Math.sqrt(1 / 3); // unit variance
}

// ── Simulated people ─────────────────────────────────────────────────────────────────────────────
const MU_MEAN = 29.3;
const MU_SD = Math.sqrt(5.2 ** 2 - 2.6 ** 2 - 2.5 ** 2);
const SIGMA_SHAPE = (2.6 / 2.5) ** 2;
const SIGMA_SCALE = 2.5 ** 2 / 2.6;

interface Person {
  starts: number[]; // true period start days, CYCLES + 1 of them
  logged: boolean[]; // whether each start was logged
}

function simulate(seed: number, scenario: Scenario): Person {
  const rng = mulberry32(seed * 7919 + SCENARIOS.indexOf(scenario));
  const mu = MU_MEAN + MU_SD * normal(rng);
  const sigma = Math.max(0.5, gamma(rng, SIGMA_SHAPE, SIGMA_SCALE));
  const drift = scenario === 'drift' ? -4 + 8 * rng() : 0;
  const starts = [0];
  for (let i = 0; i < CYCLES; i++) {
    const centre = mu + drift * (i / (CYCLES - 1) - 0.5);
    const noise = scenario === 'heavy' ? studentT3(rng) : normal(rng);
    const length = Math.min(90, Math.max(10, Math.round(centre + sigma * noise)));
    starts.push(starts[i] + length);
  }
  const logged = starts.map(() => (scenario === 'missed' ? rng() >= 0.05 : true));
  return { starts, logged };
}

// ── Predictions ──────────────────────────────────────────────────────────────────────────────────
interface Prediction {
  person: number;
  cyclesLogged: number; // true cycles completed before this prediction
  target: number; // actual next start, days after the latest start
  point: Record<Method, number>; // predicted next start, whole days after the latest start
  in50: boolean;
  in80: boolean;
}

function predictionsFor(person: Person, index: number): Prediction[] {
  const out: Prediction[] = [];
  for (let t = 0; t < CYCLES; t++) {
    // History: starts 0..t, keeping the first and the latest and dropping unlogged ones in between.
    const seen = person.starts.slice(0, t + 1).filter((_, i) => i === 0 || i === t || person.logged[i]);
    const lengths = seen.slice(1).map((s, i) => s - seen[i]);
    const target = person.starts[t + 1] - person.starts[t];
    const f = forecastLength(lengths);
    const r50 = dayRange(f.p50); // the whole days the page shows
    const r80 = dayRange(f.p80);
    const p50 = [r50.low, r50.high];
    const p80 = [r80.low, r80.high];
    out.push({
      person: index,
      cyclesLogged: t,
      target,
      point: {
        bayes: Math.round(f.mean),
        mean3: Math.round(baselineMean3(lengths)),
        last: Math.round(baselineLast(lengths)),
        fixed28: baselineFixed(),
      },
      in50: p50[0] <= target && target <= p50[1],
      in80: p80[0] <= target && target <= p80[1],
    });
  }
  return out;
}

// ── Metrics ──────────────────────────────────────────────────────────────────────────────────────
const BUCKETS: [string, (t: number) => boolean][] = [
  ['0', (t) => t === 0],
  ['1', (t) => t === 1],
  ['2', (t) => t === 2],
  ['3-5', (t) => t >= 3 && t <= 5],
  ['6-12', (t) => t >= 6],
];

const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
const share = (xs: boolean[]) => xs.filter(Boolean).length / xs.length;
const err = (p: Prediction, m: Method) => Math.abs(p.point[m] - p.target);
const round = (x: number, digits = 3) => Number(x.toFixed(digits));

/** Mean per-person difference in MAE (a - b), with a 95% CI from resampling people. */
function pairedDifference(preds: Prediction[], a: Method, b: Method, seed: number) {
  const byPerson = new Map<number, number[]>();
  for (const p of preds) {
    const d = err(p, a) - err(p, b);
    byPerson.set(p.person, [...(byPerson.get(p.person) ?? []), d]);
  }
  const perPerson = [...byPerson.values()].map(mean);
  const rng = mulberry32(seed);
  const resampled: number[] = [];
  for (let r = 0; r < BOOTSTRAP; r++) {
    let total = 0;
    for (let i = 0; i < perPerson.length; i++) total += perPerson[Math.floor(rng() * perPerson.length)];
    resampled.push(total / perPerson.length);
  }
  resampled.sort((x, y) => x - y);
  return {
    diff: round(mean(perPerson)),
    low: round(resampled[Math.floor(0.025 * BOOTSTRAP)]),
    high: round(resampled[Math.ceil(0.975 * BOOTSTRAP) - 1]),
  };
}

function evaluate(scenario: Scenario, firstSeed: number) {
  const preds = Array.from({ length: PEOPLE }, (_, i) => predictionsFor(simulate(firstSeed + i, scenario), i)).flat();
  const primary = preds.filter((p) => p.cyclesLogged >= 1);
  const later = preds.filter((p) => p.cyclesLogged >= 3);
  const mae = Object.fromEntries(METHODS.map((m) => [m, round(mean(primary.map((p) => err(p, m))))]));
  const within2 = Object.fromEntries(METHODS.map((m) => [m, round(share(primary.map((p) => err(p, m) <= 2)))]));
  const byBucket = BUCKETS.map(([label, test]) => {
    const group = preds.filter((p) => test(p.cyclesLogged));
    return {
      cycles_logged: label,
      n: group.length,
      mae: Object.fromEntries(METHODS.map((m) => [m, round(mean(group.map((p) => err(p, m))))])),
      coverage50: round(share(group.map((p) => p.in50))),
      coverage80: round(share(group.map((p) => p.in80))),
    };
  });
  const seed = firstSeed + SCENARIOS.indexOf(scenario);
  return {
    scenario,
    people: PEOPLE,
    predictions: primary.length,
    mae,
    within2,
    coverage50: round(share(later.map((p) => p.in50))),
    coverage80: round(share(later.map((p) => p.in80))),
    vs_mean3: pairedDifference(primary, 'bayes', 'mean3', seed),
    vs_last: pairedDifference(primary, 'bayes', 'last', seed + 1),
    vs_fixed28: pairedDifference(primary, 'bayes', 'fixed28', seed + 2),
    by_cycles_logged: byBucket,
  };
}

function decide(results: ReturnType<typeof evaluate>[]) {
  const by = Object.fromEntries(results.map((r) => [r.scenario, r]));
  const checks = {
    '1 main: not worse than mean3 by > 0.25 d': by.main.vs_mean3.high <= 0.25,
    '2 main: 80% range covers 75-85%': by.main.coverage80 >= 0.75 && by.main.coverage80 <= 0.85,
    '3 heavy: not worse than mean3 by > 0.25 d': by.heavy.vs_mean3.high <= 0.25,
    '3 missed: not worse than mean3 by > 0.25 d': by.missed.vs_mean3.high <= 0.25,
    '3 drift: not worse than mean3 by > 0.25 d': by.drift.vs_mean3.high <= 0.25,
  };
  return { checks, ship: Object.values(checks).every(Boolean) ? 'bayes' : 'mean3' };
}

function sha256(path: string) {
  return createHash('sha256').update(readFileSync(path)).digest('hex');
}

function git(command: string) {
  try {
    return execSync(`git ${command}`, { cwd: HERE, encoding: 'utf8' }).trim();
  } catch {
    return 'unknown';
  }
}

function markdown(split: string, out: ReturnType<typeof report>) {
  const rows = out.results
    .map(
      (r) =>
        `| ${r.scenario} | ${r.mae.bayes} | ${r.mae.mean3} | ${r.mae.last} | ${r.mae.fixed28} | ` +
        `${r.vs_mean3.diff} (${r.vs_mean3.low} to ${r.vs_mean3.high}) | ${r.within2.bayes} | ${r.within2.mean3} | ` +
        `${r.coverage50} | ${r.coverage80} |`,
    )
    .join('\n');
  const buckets = out.results
    .map(
      (r) =>
        `\n**${r.scenario}**\n\n| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |\n` +
        '|---|---|---|---|---|---|---|---|\n' +
        r.by_cycles_logged
          .map(
            (b) =>
              `| ${b.cycles_logged} | ${b.n} | ${b.mae.bayes} | ${b.mae.mean3} | ${b.mae.last} | ${b.mae.fixed28} | ` +
              `${b.coverage50} | ${b.coverage80} |`,
          )
          .join('\n'),
    )
    .join('\n');
  const checks = Object.entries(out.decision.checks)
    .map(([k, v]) => `- ${v ? 'PASS' : 'FAIL'}: ${k}`)
    .join('\n');
  return `# Next-period prediction: ${split} split

Simulated people (${PEOPLE} per scenario, ${CYCLES} cycles each, seeds from ${out.first_seed}); see the header of
\`eval/run_cycle_eval.ts\` for how they are generated and why the main scenario favours the Bayesian model.
Errors are in days between the predicted and the actual next start, over predictions made after 1-12 logged
cycles. Coverage is over predictions made after 3 or more logged cycles.

| Scenario | MAE Bayes | MAE mean of last 3 | MAE last cycle | MAE 28 days | Bayes - mean3 (95% CI) | Within 2 d, Bayes | Within 2 d, mean3 | 50% range covers | 80% range covers |
|---|---|---|---|---|---|---|---|---|---|
${rows}

## By number of cycles logged (MAE, days; range coverage)
${buckets}

## Ship rule (written before the fresh run)

\`\`\`
${SHIP_RULE}
\`\`\`

${checks}

**Decision: ship ${out.decision.ship}.**

Code: predictor sha256 \`${out.predictor_sha256}\`, this script sha256 \`${out.script_sha256}\`,
on commit \`${out.commit}\`${out.dirty ? ' with uncommitted changes' : ''}.
`;
}

function report(split: 'dev' | 'fresh') {
  const firstSeed = SEEDS[split];
  const results = SCENARIOS.map((s) => evaluate(s, firstSeed));
  return {
    split,
    first_seed: firstSeed,
    results,
    decision: decide(results),
    ship_rule: SHIP_RULE,
    predictor_sha256: sha256(PREDICTOR),
    script_sha256: sha256(fileURLToPath(import.meta.url)),
    commit: git('rev-parse --short HEAD'),
    dirty: git('status --porcelain') !== '',
  };
}

const splitArg = process.argv[process.argv.indexOf('--split') + 1];
if (splitArg !== 'dev' && splitArg !== 'fresh') {
  console.error('Usage: node --experimental-strip-types eval/run_cycle_eval.ts --split dev|fresh');
  process.exit(2);
}
const out = report(splitArg);
const dir = join(HERE, 'results');
mkdirSync(dir, { recursive: true });
const name = splitArg === 'fresh' ? 'cycle_eval' : 'cycle_eval_dev';
writeFileSync(join(dir, `${name}.json`), JSON.stringify(out, null, 2) + '\n');
writeFileSync(join(dir, `${name}.md`), markdown(splitArg, out));
console.log(markdown(splitArg, out));
