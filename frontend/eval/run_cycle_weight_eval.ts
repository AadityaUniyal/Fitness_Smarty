// Offline evaluation of the browser cycle-adjusted weight trend vs raw EMA.
//
//   node --experimental-strip-types eval/run_cycle_weight_eval.ts --split dev
//   node --experimental-strip-types eval/run_cycle_weight_eval.ts --split fresh

import { createHash } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { cycleAdjustedTrend, lutealBump } from '../src/her/cycle/weightTrend.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const RESULTS = join(HERE, 'results');

const SEEDS = { dev: 3_000, fresh: 93_000 };
const PEOPLE = 2_000;
const DAYS = 90;
const BOOTSTRAP = 2_000;
const GAIN_SIGNAL_KG = 0.25; // 7-day trend rise >= 0.25 kg triggers "you're gaining"

const SHIP_RULE = `Ship the cycle-adjusted weight trend on the Cycle page only if, on the fresh split:
  1. On weight-stable people with phase-linked water retention, the false "you're gaining" signal
     rate is lower than raw EMA by at least 3 percentage points, with 95% bootstrap CI excluding 0;
  2. On people actually gaining (+0.25 kg/week), true-gain detection rate by day 21 drops by no
     more than 3 percentage points compared to raw EMA.`;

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

function normal(rng: () => number): number {
  const u = 1 - rng();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rng());
}

function bootstrapDiff(a: number[], b: number[], seed: number) {
  const rng = mulberry32(seed);
  const n = a.length;
  const diffs = a.map((x, i) => b[i] - x);
  const point = diffs.reduce((s, d) => s + d, 0) / n;
  const samples: number[] = [];
  for (let r = 0; r < BOOTSTRAP; r++) {
    let s = 0;
    for (let i = 0; i < n; i++) s += diffs[Math.floor(rng() * n)];
    samples.push(s / n);
  }
  samples.sort((x, y) => x - y);
  return {
    diff: Number(point.toFixed(4)),
    ci95_low: Number(samples[Math.floor(0.025 * BOOTSTRAP)].toFixed(4)),
    ci95_high: Number(samples[Math.floor(0.975 * BOOTSTRAP)].toFixed(4)),
  };
}

function run(split: 'dev' | 'fresh') {
  const seed = SEEDS[split];
  const rng = mulberry32(seed);
  const startMs = Date.UTC(2026, 0, 1);

  const stableRawFalse: number[] = [];
  const stableAdjFalse: number[] = [];
  const gainRawDetected: number[] = [];
  const gainAdjDetected: number[] = [];

  for (let i = 0; i < PEOPLE; i++) {
    const gaining = i >= PEOPLE / 2;
    const cycleLen = 26 + Math.floor(rng() * 8); // 26..33 days
    const waterAmp = 0.3 + rng() * 1.2; // 0.3..1.5 kg
    const baseKg = 55 + rng() * 25;
    const slopePerDay = gaining ? 0.25 / 7 : 0;

    const periods: string[] = [];
    for (let d = 0; d < DAYS; d += cycleLen) {
      periods.push(new Date(startMs + d * 86_400_000).toISOString().slice(0, 10));
    }

    const weights: { measured_on: string; weight_kg: number }[] = [];
    for (let d = 0; d < DAYS; d++) {
      const iso = new Date(startMs + d * 86_400_000).toISOString().slice(0, 10);
      const water = waterAmp * lutealBump(d % cycleLen, cycleLen);
      const w = baseKg + slopePerDay * d + water + normal(rng) * 0.35;
      weights.push({ measured_on: iso, weight_kg: Number(w.toFixed(2)) });
    }

    const res = cycleAdjustedTrend(weights, periods, cycleLen);
    const pts = res.points;

    if (!gaining) {
      let rawFlags = 0;
      let adjFlags = 0;
      let checks = 0;
      for (let d = 21; d < DAYS; d++) {
        checks++;
        if (pts[d].raw_trend_kg - pts[d - 7].raw_trend_kg >= GAIN_SIGNAL_KG) rawFlags++;
        if (pts[d].adjusted_trend_kg - pts[d - 7].adjusted_trend_kg >= GAIN_SIGNAL_KG) adjFlags++;
      }
      stableRawFalse.push(rawFlags / checks);
      stableAdjFalse.push(adjFlags / checks);
    } else {
      const rawDet = pts[21].raw_trend_kg - pts[0].raw_trend_kg >= GAIN_SIGNAL_KG ? 1 : 0;
      const adjDet = pts[21].adjusted_trend_kg - pts[0].adjusted_trend_kg >= GAIN_SIGNAL_KG ? 1 : 0;
      gainRawDetected.push(rawDet);
      gainAdjDetected.push(adjDet);
    }
  }

  const falseDiff = bootstrapDiff(stableRawFalse, stableAdjFalse, seed + 1); // negative = reduction
  const detDiff = bootstrapDiff(gainRawDetected, gainAdjDetected, seed + 2);
  const ship = falseDiff.ci95_high <= -0.03 && detDiff.ci95_low >= -0.03;

  return {
    split,
    seed,
    people: PEOPLE,
    ship_rule_hash: createHash('sha256').update(SHIP_RULE).digest('hex').slice(0, 12),
    stable_false_gain_rate: {
      raw: Number((stableRawFalse.reduce((a, b) => a + b, 0) / stableRawFalse.length).toFixed(4)),
      adjusted: Number((stableAdjFalse.reduce((a, b) => a + b, 0) / stableAdjFalse.length).toFixed(4)),
      adj_minus_raw: falseDiff,
    },
    true_gain_detected_day21: {
      raw: Number((gainRawDetected.reduce((a, b) => a + b, 0) / gainRawDetected.length).toFixed(4)),
      adjusted: Number((gainAdjDetected.reduce((a, b) => a + b, 0) / gainAdjDetected.length).toFixed(4)),
      adj_minus_raw: detDiff,
    },
    ship,
  };
}

const splitArg = process.argv.includes('--split') ? process.argv[process.argv.indexOf('--split') + 1] : 'dev';
const split = splitArg === 'fresh' ? 'fresh' : 'dev';
const res = run(split);
mkdirSync(RESULTS, { recursive: true });
writeFileSync(join(RESULTS, `cycle_weight_${split}.json`), JSON.stringify(res, null, 2) + '\n');
console.log(JSON.stringify(res, null, 2));
