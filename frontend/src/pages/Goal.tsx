import { Check } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  LOOKS,
  PhaseStrip,
  RoadmapChart,
  statusLine,
} from "@/components/Roadmap";
import {
  Button,
  Card,
  cx,
  Field,
  InlineError,
  Input,
  PageHeader,
  Segmented,
  Spinner,
} from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { addDays, localToday } from "@/lib/dates";
import type { BodyType, GoalInput, Look, RoadmapData } from "@/lib/types";
import { useAsync } from "@/lib/useAsync";

const BODY_TYPES: { value: BodyType; label: string; hint: string }[] = [
  {
    value: "lean",
    label: "Lean",
    hint: "Muscle outlines show; little to pinch at the waist",
  },
  {
    value: "average",
    label: "In between",
    hint: "Some softness at the waist; muscles faint",
  },
  {
    value: "soft",
    label: "Soft",
    hint: "Clear fat at the waist and hips; muscles hidden",
  },
];

type When = "realistic" | "date";
type Start = "describe" | "tape";

export function GoalPage() {
  const user = useUser();
  const navigate = useNavigate();
  const current = useAsync(api.goal);
  const [look, setLook] = useState<Look | null>(null);
  const [start, setStart] = useState<Start>("describe");
  const [bodyType, setBodyType] = useState<BodyType>("average");
  const [waist, setWaist] = useState("");
  const [neck, setNeck] = useState("");
  const [hip, setHip] = useState("");
  const [when, setWhen] = useState<When>("realistic");
  const [deadline, setDeadline] = useState(addDays(localToday(), 16 * 7));
  const [preview, setPreview] = useState<RoadmapData | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const needsHip = user.sex === "female";

  useEffect(() => {
    const g = current.data?.goal;
    if (g && look === null) {
      setLook(g.look);
      if (g.deadline) {
        setWhen("date");
        setDeadline(g.deadline);
      }
    }
  }, [current.data, look]);

  const tapeReady =
    start === "tape" &&
    Number(waist) > 0 &&
    Number(neck) > 0 &&
    (!needsHip || Number(hip) > 0);
  const input: GoalInput | null = look
    ? {
        look,
        deadline: when === "date" ? deadline : null,
        body_type: start === "describe" ? bodyType : null,
        tape: tapeReady
          ? {
              waist_cm: Number(waist),
              neck_cm: Number(neck),
              hip_cm: needsHip ? Number(hip) : null,
            }
          : null,
      }
    : null;
  const key = JSON.stringify(input);

  useEffect(() => {
    if (!input) return;
    let cancelled = false;
    setPreviewError(null);
    const t = window.setTimeout(() => {
      api
        .previewGoal(input)
        .then((r) => !cancelled && setPreview(r))
        .catch((e) => !cancelled && setPreviewError(messageOf(e)));
    }, 350);
    return () => {
      cancelled = true;
      window.clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!input) return;
    setError(null);
    setSaving(true);
    try {
      await api.setGoal(input);
      navigate("/", { viewTransition: true });
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSaving(false);
    }
  }

  if (!current.data && !current.error) return <Spinner />;
  const minDate = addDays(localToday(), 28);

  return (
    <form onSubmit={save} className="space-y-6">
      <PageHeader
        eyebrow="Your roadmap"
        title="Pick your look"
        subtitle="Smarty turns it into phases, food and training, and re-plans every week from what actually happens."
      />

      <section aria-labelledby="look-heading">
        <h2
          id="look-heading"
          className="mb-3 text-sm font-bold tracking-[0.14em] text-muted uppercase"
        >
          1 · The look you want
        </h2>
        <div
          role="radiogroup"
          aria-labelledby="look-heading"
          className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
        >
          {LOOKS.map((l) => {
            const active = look === l.value;
            return (
              <button
                key={l.value}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => setLook(l.value)}
                className={cx(
                  "press rounded-3xl border p-5 text-left transition-colors",
                  active
                    ? "border-lime bg-lime text-night"
                    : "border-line bg-surface hover:border-fg/30",
                )}
              >
                <span className="flex items-center justify-between text-xl font-extrabold">
                  {l.label}
                  {active && <Check className="size-5" aria-hidden />}
                </span>
                <span
                  className={cx(
                    "mt-1 block text-sm",
                    active ? "text-night/75" : "text-muted",
                  )}
                >
                  {l.blurb}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      <section aria-labelledby="start-heading" className="space-y-3">
        <h2
          id="start-heading"
          className="text-sm font-bold tracking-[0.14em] text-muted uppercase"
        >
          2 · Where you are now
        </h2>
        <Segmented
          label="How to describe where you are"
          value={start}
          onChange={setStart}
          options={[
            { value: "describe", label: "Describe it" },
            { value: "tape", label: "Use a tape measure" },
          ]}
        />
        {start === "describe" ? (
          <div
            role="radiogroup"
            aria-label="Body type"
            className="grid grid-cols-1 gap-3 sm:grid-cols-3"
          >
            {BODY_TYPES.map((b) => (
              <button
                key={b.value}
                type="button"
                role="radio"
                aria-checked={bodyType === b.value}
                onClick={() => setBodyType(b.value)}
                className={cx(
                  "press rounded-2xl border p-4 text-left",
                  bodyType === b.value
                    ? "border-lime bg-lime-soft"
                    : "border-line bg-surface hover:border-fg/30",
                )}
              >
                <span className="block font-extrabold">{b.label}</span>
                <span className="mt-0.5 block text-sm text-muted">
                  {b.hint}
                </span>
              </button>
            ))}
          </div>
        ) : (
          <Card>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <Field
                label="Waist (cm)"
                htmlFor="goal-waist"
                hint="At the navel"
              >
                <Input
                  id="goal-waist"
                  inputMode="decimal"
                  value={waist}
                  onChange={(e) => setWaist(e.target.value)}
                />
              </Field>
              <Field
                label="Neck (cm)"
                htmlFor="goal-neck"
                hint="Below the larynx"
              >
                <Input
                  id="goal-neck"
                  inputMode="decimal"
                  value={neck}
                  onChange={(e) => setNeck(e.target.value)}
                />
              </Field>
              {needsHip && (
                <Field label="Hip (cm)" htmlFor="goal-hip" hint="Widest point">
                  <Input
                    id="goal-hip"
                    inputMode="decimal"
                    value={hip}
                    onChange={(e) => setHip(e.target.value)}
                  />
                </Field>
              )}
            </div>
            <p className="mt-3 text-sm text-muted">
              The US Navy tape formula. Usually within a few points; Smarty
              shows a range, never one exact number.
            </p>
          </Card>
        )}
      </section>

      <section aria-labelledby="when-heading" className="space-y-3">
        <h2
          id="when-heading"
          className="text-sm font-bold tracking-[0.14em] text-muted uppercase"
        >
          3 · When
        </h2>
        <Segmented
          label="Deadline"
          value={when}
          onChange={setWhen}
          options={[
            { value: "realistic", label: "Whenever is realistic" },
            { value: "date", label: "By a date" },
          ]}
        />
        {when === "date" && (
          <div className="max-w-xs">
            <Field
              label="Date"
              htmlFor="goal-deadline"
              hint="At least 4 weeks away. Smarty says so if it's too soon to be safe."
            >
              <Input
                id="goal-deadline"
                type="date"
                min={minDate}
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
              />
            </Field>
          </div>
        )}
      </section>

      {look && (
        <Card title="Your roadmap, if you start today">
          <div aria-live="polite">
            {preview ? (
              <>
                <RoadmapChart roadmap={preview} height={200} />
                <div className="mt-4">
                  <PhaseStrip phases={preview.phases} weeks={preview.weeks} />
                </div>
                <p
                  className={cx(
                    "mt-3 text-sm font-semibold",
                    preview.reaches_target ? "text-lime" : "text-sun",
                  )}
                >
                  {statusLine(preview)}
                </p>
                <ul className="mt-3 space-y-1 text-sm text-muted">
                  {(preview.reasons ?? []).map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
                <p className="mt-3 text-sm">
                  Protein {preview.protein_g_per_kg} g per kg · training goal{" "}
                  {preview.training_goal.replace("_", " ")}.
                </p>
              </>
            ) : previewError ? (
              <InlineError message={previewError} />
            ) : (
              <p className="text-muted">Working it out…</p>
            )}
          </div>
        </Card>
      )}

      <InlineError message={error} />
      <div className="flex flex-wrap gap-3">
        <Button
          type="submit"
          size="lg"
          disabled={!look || saving || (start === "tape" && !tapeReady)}
        >
          {saving
            ? "Saving…"
            : current.data?.goal
              ? "Update my roadmap"
              : "Start my roadmap"}
        </Button>
        <p className="self-center text-sm text-muted">
          Not medical advice. Safety limits on calories and speed always apply.
        </p>
      </div>
    </form>
  );
}
