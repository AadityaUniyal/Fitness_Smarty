import { ArrowRight, Ruler, Target } from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, messageOf } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { formatShort, localToday } from "@/lib/dates";
import type {
  GoalInfo,
  Look,
  Measurement,
  RoadmapData,
  RoadmapPhase,
} from "@/lib/types";
import { useAsync } from "@/lib/useAsync";
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  cx,
  EmptyState,
  Field,
  InlineError,
  Input,
} from "./ui";

export const LOOKS: { value: Look; label: string; blurb: string }[] = [
  {
    value: "muscular",
    label: "Muscular",
    blurb:
      "Bigger and built. Slow building phases with short lean-outs between them.",
  },
  {
    value: "fit",
    label: "Fit and athletic",
    blurb: "Lean with visible muscle. Lean out first if needed, then build.",
  },
  {
    value: "slim",
    label: "Slim and toned",
    blurb:
      "Less fat, muscle kept. Steady fat loss with diet breaks and high protein.",
  },
  {
    value: "strong",
    label: "Strong",
    blurb: "Lift heavier. Strength blocks at about the same body weight.",
  },
  {
    value: "healthy",
    label: "Healthy",
    blurb: "Feel good and stay where you are. Balanced training, no dieting.",
  },
];

export const PHASE_COLORS: Record<RoadmapPhase["kind"], string> = {
  lean_out: "#ff5ca8",
  build: "#d4ff3a",
  recomp: "#5b84ff",
  maintain: "#9aa0a6",
  diet_break: "#ffd166",
  strength: "#5b84ff",
};

const pct = (v: number) => `${Math.round(v * 100)}%`;

const tooltipStyle = {
  borderRadius: 14,
  border: "1px solid rgb(255 255 255 / 0.1)",
  background: "#1c1c1f",
  color: "#f3f3ef",
};

/** Coloured bar of the phases, each as wide as its share of the timeline. */
export function PhaseStrip({
  phases,
  weeks,
}: {
  phases: RoadmapPhase[];
  weeks: number;
}) {
  return (
    <div>
      <div className="flex h-3 overflow-hidden rounded-full" aria-hidden>
        {phases.map((p) => (
          <span
            key={p.start_week}
            style={{
              width: `${(p.weeks / weeks) * 100}%`,
              background: PHASE_COLORS[p.kind],
            }}
          />
        ))}
      </div>
      <ol
        className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm"
        aria-label="Phases"
      >
        {phases.map((p) => (
          <li key={p.start_week} className="flex items-center gap-1.5">
            <span
              className="size-2.5 rounded-full"
              style={{ background: PHASE_COLORS[p.kind] }}
              aria-hidden
            />
            <span className="font-bold">{p.label}</span>
            <span className="text-muted">
              {p.weeks} wk{p.weeks === 1 ? "" : "s"}
              {p.rate
                ? ` · ${p.rate > 0 ? "+" : "−"}${Math.abs(p.rate * 100)
                    .toFixed(2)
                    .replace(/\.?0+$/, "")}%/wk`
                : ""}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Body fat over the plan: the likely range (80%), the expected path, and the look's band. */
export function RoadmapChart({
  roadmap,
  height = 240,
}: {
  roadmap: RoadmapData;
  height?: number;
}) {
  const data = roadmap.path.map((p) => ({
    week: p.week,
    mid: +(p.body_fat * 100).toFixed(1),
    range: [
      +(p.body_fat_lo * 100).toFixed(1),
      +(p.body_fat_hi * 100).toFixed(1),
    ] as [number, number],
    weight: p.weight,
  }));
  const lows = data.map((d) => d.range[0]);
  const highs = data.map((d) => d.range[1]);
  const band = roadmap.band ? roadmap.band.map((v) => v * 100) : null;
  const min = Math.floor(Math.min(...lows, band ? band[0] : 100) - 1);
  const max = Math.ceil(Math.max(...highs, band ? band[1] : 0) + 1);
  return (
    <div
      style={{ height }}
      role="img"
      aria-label={`Body fat from about ${pct(roadmap.path[0].body_fat)} now to about ${pct(roadmap.path[roadmap.path.length - 1].body_fat)} at week ${roadmap.weeks}.`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={data}
          margin={{ top: 8, right: 8, bottom: 0, left: -18 }}
        >
          <CartesianGrid vertical={false} stroke="rgb(255 255 255 / 0.06)" />
          {band && (
            <ReferenceArea
              y1={band[0]}
              y2={band[1]}
              fill="#d4ff3a"
              fillOpacity={0.12}
              stroke="#d4ff3a"
              strokeOpacity={0.4}
              strokeDasharray="4 4"
            />
          )}
          <XAxis
            dataKey="week"
            tick={{ fill: "#9aa0a6", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(w) => (w === 0 ? "now" : `wk ${w}`)}
          />
          <YAxis
            domain={[min, max]}
            tick={{ fill: "#9aa0a6", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            unit="%"
            width={48}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            itemStyle={{ color: "#f3f3ef", fontWeight: 700 }}
            labelFormatter={(w) => (w === 0 ? "Now" : `Week ${w}`)}
            formatter={(value, name) =>
              name === "range"
                ? [
                    `${(value as number[])[0]}–${(value as number[])[1]}%`,
                    "Likely range",
                  ]
                : [`${value}%`, "Expected body fat"]
            }
          />
          <Area
            dataKey="range"
            stroke="none"
            fill="#5b84ff"
            fillOpacity={0.25}
            isAnimationActive={false}
          />
          <Line
            dataKey="mid"
            stroke="#f3f3ef"
            strokeWidth={2.5}
            dot={false}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function weekOfGoal(goal: GoalInfo, today = localToday()): number {
  const days = (Date.parse(today) - Date.parse(goal.start_date)) / 86_400_000;
  return Math.max(1, Math.floor(days / 7) + 1);
}

export function statusLine(roadmap: RoadmapData): string {
  if (roadmap.reaches_target)
    return `On course for ${roadmap.look_label.toLowerCase()} by week ${roadmap.weeks}.`;
  if (roadmap.earliest_weeks)
    return `Getting as close as is safe. Realistic in about ${roadmap.earliest_weeks} weeks.`;
  return "Getting as close as is safe for now.";
}

/** Home's roadmap card: this week's phase, where you are, and whether the plan reaches the look. */
export function RoadmapSummary({
  goal,
  roadmap,
}: {
  goal: GoalInfo;
  roadmap: RoadmapData;
}) {
  const e = roadmap.estimate;
  const lo = Math.max(e.body_fat - 1.28 * e.body_fat_sd, 0.03);
  const hi = e.body_fat + 1.28 * e.body_fat_sd;
  const week = roadmap.this_week;
  return (
    <Card
      title={`${roadmap.look_label} roadmap`}
      tone="white"
      action={
        <ButtonLink to="/progress" variant="ghost" size="sm">
          Full roadmap <ArrowRight className="size-4" aria-hidden />
        </ButtonLink>
      }
    >
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold tracking-[0.18em] text-muted uppercase">
            Week {weekOfGoal(goal)} · this phase
          </p>
          <p className="mt-1 flex items-center gap-2 text-3xl font-extrabold">
            <span
              className="size-3 rounded-full"
              style={{ background: PHASE_COLORS[week.kind] }}
              aria-hidden
            />
            {week.label}
          </p>
          <p className="mt-1 text-sm text-muted">
            {week.rate_kg_per_week === 0
              ? "Holding your weight"
              : `${week.rate_kg_per_week > 0 ? "Gaining" : "Losing"} about ${Math.abs(week.rate_kg_per_week).toFixed(2)} kg a week`}
            {" · "}
            {week.weeks_left_in_phase} week
            {week.weeks_left_in_phase === 1 ? "" : "s"} in this phase
          </p>
        </div>
        <div className="text-right">
          <p className="text-xs font-bold tracking-[0.18em] text-muted uppercase">
            Body fat now
          </p>
          <p className="text-3xl font-extrabold tabular-nums">
            ~{pct(e.body_fat)}
          </p>
          <p className="text-sm text-muted">
            likely {pct(lo)}–{pct(hi)}
            {roadmap.band &&
              ` · aim ${pct(roadmap.band[0])}–${pct(roadmap.band[1])}`}
          </p>
        </div>
      </div>
      <div className="mt-5">
        <PhaseStrip phases={roadmap.phases} weeks={roadmap.weeks} />
      </div>
      <p
        className={cx(
          "mt-4 text-sm font-semibold",
          roadmap.reaches_target ? "text-lime" : "text-sun",
        )}
      >
        {statusLine(roadmap)}
      </p>
    </Card>
  );
}

export function PickLookCard() {
  return (
    <Card tone="lime">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-xl">
          <p className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] uppercase">
            <Target className="size-4" aria-hidden /> Your roadmap
          </p>
          <p className="mt-2 text-2xl font-extrabold">
            What do you want to look like?
          </p>
          <p className="mt-1 text-[15px]">
            Pick a look (muscular, fit, slim, strong or healthy) and Smarty
            plans the phases, food and training to get you there, then re-plans
            every week from what actually happens.
          </p>
        </div>
        <ButtonLink to="/goal" size="lg">
          Pick my look
        </ButtonLink>
      </div>
    </Card>
  );
}

/** Progress tab: the full roadmap with its reasons, the body estimate, and tape measurements. */
export function RoadmapPanel() {
  const view = useAsync(api.goal);
  if (!view.data) {
    if (view.error) return <InlineError message={view.error} />;
    return <p className="py-8 text-center text-muted">Loading your roadmap…</p>;
  }
  const { goal, roadmap, reasons } = view.data;
  if (!goal || !roadmap) return <PickLookCard />;
  const e = roadmap.estimate;
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
      <div className="space-y-5 lg:col-span-3">
        <Card
          title={`${roadmap.look_label} · ${roadmap.weeks} weeks ahead`}
          action={
            <ButtonLink to="/goal" variant="ghost" size="sm">
              Change look
            </ButtonLink>
          }
        >
          <RoadmapChart roadmap={roadmap} />
          <p className="mt-2 text-xs text-muted">
            White line: expected body fat. Blue: the likely range (8 in 10).
            Green band: the {roadmap.look_label.toLowerCase()} range.
          </p>
          <div className="mt-5">
            <PhaseStrip phases={roadmap.phases} weeks={roadmap.weeks} />
          </div>
          <p
            className={cx(
              "mt-4 text-sm font-semibold",
              roadmap.reaches_target ? "text-lime" : "text-sun",
            )}
          >
            {statusLine(roadmap)}
          </p>
        </Card>
        <Card title="Why this plan">
          <ol className="space-y-2 text-[15px]">
            {reasons.map((r) => (
              <li key={r} className="flex gap-2">
                <span
                  className="mt-2 size-1.5 shrink-0 rounded-full bg-lime"
                  aria-hidden
                />
                {r}
              </li>
            ))}
          </ol>
          <p className="mt-4 text-xs text-muted">
            Re-planned every Monday from your weigh-ins, food log, workouts and
            measurements. Only the first week of a plan is used; next week it is
            made again with new data.
          </p>
        </Card>
      </div>
      <div className="space-y-5 lg:col-span-2">
        <Card title="Your body, as Smarty sees it" tone="blue">
          <dl className="grid grid-cols-2 gap-4">
            <Stat label="Fat" value={`${e.fat_kg.toFixed(1)} kg`} />
            <Stat label="Lean mass" value={`${e.lean_kg.toFixed(1)} kg`} />
            <Stat
              label="Body fat"
              value={`${pct(e.body_fat)} ± ${Math.round(e.body_fat_sd * 100)}`}
            />
            <Stat
              label="Daily burn"
              value={`${Math.round(e.tdee / 10) * 10} kcal`}
            />
          </dl>
          <p className="mt-4 text-xs">
            Estimates with honest ranges. Weigh in most mornings and add waist
            and neck once a week to narrow them. The burn includes how your
            logging usually compares with what you eat, so it's in the same
            units as your log.
          </p>
        </Card>
        <MeasurementsCard onSaved={view.reload} />
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs font-bold tracking-[0.14em] uppercase">{label}</dt>
      <dd className="mt-0.5 text-2xl font-extrabold tabular-nums">{value}</dd>
    </div>
  );
}

/** Weekly waist and neck (and hip for women): the Navy formula gives a body-fat reading the model can use. */
export function MeasurementsCard({ onSaved }: { onSaved?: () => void }) {
  const user = useUser();
  const list = useAsync(api.measurements);
  const [waist, setWaist] = useState("");
  const [neck, setNeck] = useState("");
  const [hip, setHip] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const needsHip = user.sex === "female";

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await api.saveMeasurement({
        measured_on: localToday(),
        waist_cm: Number(waist),
        neck_cm: Number(neck),
        hip_cm: needsHip ? Number(hip) : null,
      });
      setWaist("");
      setNeck("");
      setHip("");
      list.reload();
      onSaved?.();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSaving(false);
    }
  }

  const rows: Measurement[] = list.data ?? [];
  return (
    <Card
      title="Tape measurements"
      action={<Ruler className="size-4 text-muted" aria-hidden />}
    >
      <form onSubmit={save} className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Field label="Waist (cm)" htmlFor="tape-waist">
          <Input
            id="tape-waist"
            inputMode="decimal"
            required
            value={waist}
            onChange={(e) => setWaist(e.target.value)}
          />
        </Field>
        <Field label="Neck (cm)" htmlFor="tape-neck">
          <Input
            id="tape-neck"
            inputMode="decimal"
            required
            value={neck}
            onChange={(e) => setNeck(e.target.value)}
          />
        </Field>
        {needsHip && (
          <Field label="Hip (cm)" htmlFor="tape-hip">
            <Input
              id="tape-hip"
              inputMode="decimal"
              required
              value={hip}
              onChange={(e) => setHip(e.target.value)}
            />
          </Field>
        )}
        <div className="col-span-full flex items-center gap-3">
          <Button type="submit" size="sm" disabled={saving}>
            {saving ? "Saving…" : "Save today"}
          </Button>
          <p className="text-xs text-muted">
            Waist at the navel, neck below the larynx
            {needsHip ? ", hip at the widest point" : ""}.
          </p>
        </div>
      </form>
      <InlineError message={error} />
      {rows.length === 0 ? (
        <div className="mt-4">
          <EmptyState
            title="No measurements yet"
            body="Optional, but it's the best signal at home for telling fat from muscle."
          />
        </div>
      ) : (
        <ul className="mt-4 divide-y divide-line text-sm">
          {rows
            .slice(-5)
            .reverse()
            .map((m) => (
              <li key={m.measured_on} className="flex justify-between py-2">
                <span>{formatShort(m.measured_on)}</span>
                <span className="text-muted">
                  waist {m.waist_cm} · neck {m.neck_cm}
                  {m.hip_cm ? ` · hip ${m.hip_cm}` : ""}
                </span>
                {m.body_fat !== null && (
                  <Badge tone="blue">~{pct(m.body_fat)}</Badge>
                )}
              </li>
            ))}
        </ul>
      )}
    </Card>
  );
}
