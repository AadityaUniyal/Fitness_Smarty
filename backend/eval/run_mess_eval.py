"""Evaluate mess mode as fixed in eval/MESS_PROTOCOL.md.

    python -m eval.run_mess_eval --set dev     # development: seeds 0-199, prints, writes nothing
    python -m eval.run_mess_eval --set fresh   # held-out: seeds 31,000-31,999, writes results/mess_eval.*

Methods: the scaled thali (every served dish at one portion, scaled to the calorie target), the planner on the menu
with add-ons at the snack only, and the planner on the menu with add-ons at every meal (what ships). Menus are drawn
from dishes common in North Indian hostel messes; that is an assumption, not a survey. Needs the INDB build.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

from app.coach.targets import _macros
from app.nutrition.catalog import get_catalog
from app.planner.optimise import Targets, meets_target, solve_planner, totals
from app.planner.service import MESS_MEALS, build_mess_problem
from eval import run_planner_eval as v1
from eval.run_planner_v2_eval import height_cm

SEED_SETS = {"dev": range(0, 200), "fresh": range(31_000, 32_000)}  # deviation 1: run 2
RESULTS = Path(__file__).resolve().parent / "results"

BREAKFAST_BASES = ["BFP045", "BFP043", "ASC097", "ASC098", "USDA172688", "ASC144"]  # poha .. idli
DALS = ["ASC151", "ASC155", "ASC157", "ASC165", "ASC162", "ASC161", "ASC167"]  # moong .. sambar
VEGETABLES = ["ASC171", "BFP269", "BFP239", "ASC193"]  # aloo gobi, bhindi, aloo sabzi, matar
PANEER = ["ASC191", "ASC215", "ASC226"]  # matar paneer, palak paneer, kadhai paneer
CURD_OR_RAITA = ["ASC273", "USDA171284"]
NON_VEG_DINNER = ["ASC240", "BFP240"]  # chicken curry, egg curry


def person(seed: int) -> tuple[Targets, bool]:
    """Targets and diet, drawn as make_person draws them (kcal, weight, veg), with version 2's protein rule."""
    rng = random.Random(seed)
    kcal, weight, veg = rng.uniform(1400, 3200), rng.uniform(45, 110), rng.random() < v1.VEG_SHARE
    _, height = height_cm(seed)
    protein, carbs, fat = _macros(round(kcal), weight, height)
    return Targets(round(kcal), protein, carbs, fat), veg


def menu(seed: int, veg: bool) -> dict[str, list[str]]:
    rng = random.Random(f"mess-menu-{seed}")
    base = rng.choice(BREAKFAST_BASES)
    breakfast = [base] + (["ASC167"] if base == "ASC144" else []) + ["ASC001"]
    for code in ("USDA171265", "USDA171284", "USDA173944"):  # milk, curd, banana
        if rng.random() < 0.5:
            breakfast.append(code)
    if not veg and rng.random() < 0.4:
        breakfast.append(rng.choice(["USDA173424", "ASC059"]))  # boiled eggs or egg bhurji
    out = {"breakfast": list(dict.fromkeys(breakfast))}
    for meal in ("lunch", "dinner"):
        dishes = ["ASC096", "ASC113" if rng.random() < 0.8 else "BFP134", rng.choice(DALS), rng.choice(VEGETABLES)]
        if rng.random() < 0.2:
            dishes.append(rng.choice(PANEER))
        if rng.random() < 0.5:
            dishes.append(rng.choice(CURD_OR_RAITA))
        if rng.random() < 0.3:
            dishes.append("ASC260")  # salad
        if meal == "dinner" and not veg and rng.random() < 0.3:
            dishes.append(rng.choice(NON_VEG_DINNER))
        out[meal] = list(dict.fromkeys(dishes))
    return out


def thali(problem, t: Targets) -> dict[str, float]:
    """Every served dish at one portion, all scaled by one factor (0.5-2) to the calorie target; no snack."""
    served = [c for m in MESS_MEALS for c in problem.candidates[m] if not c.addon]
    raw = {k: sum(getattr(c, k) for c in served) for k in ("kcal", "protein", "carbs", "fat")}
    f = min(2.0, max(0.5, t.kcal / raw["kcal"]))
    return {k: v * f for k, v in raw.items()}


def evaluate(seeds: range, name: str) -> dict:
    foods = get_catalog().foods
    path = v1.CHECKPOINTS / f"mess_{name}_{v1.commit()}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["seed"]] = row
        print(f"resuming: {len(done)} people already done ({path.name})", file=sys.stderr)
    rows = []
    for seed in seeds:
        if seed in done:
            rows.append(done[seed])
            continue
        t, veg = person(seed)
        m = menu(seed, veg)
        snack_only, _ = build_mess_problem(t, m, veg, foods, [], addons_at_meals=False)
        full, _ = build_mess_problem(t, m, veg, foods, [])
        plan_snack = solve_planner(snack_only)
        plan_full = solve_planner(full)
        th = thali(full, t)
        row = {
            "seed": seed,
            "veg": veg,
            "thali": bool(meets_target(t, th)),
            "menu_only": plan_snack is not None and bool(meets_target(t, totals(plan_snack))),
            "menu_addons": plan_full is not None and bool(meets_target(t, totals(plan_full))),
            "thali_protein": th["protein"] / t.protein,
            "menu_addons_protein": totals(plan_full)["protein"] / t.protein if plan_full else 0.0,
            "addons": sum(c.addon for items in plan_full.meals.values() for c, _ in items) if plan_full else 0,
            "addons_main_meals": sum(c.addon for mm in MESS_MEALS for c, _ in plan_full.meals[mm]) if plan_full else 0,
            "ms": plan_full.seconds * 1000 if plan_full else None,
        }
        rows.append(row)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        if len(rows) % 50 == 0:
            print(f"{len(rows)} of {len(seeds)} people done", file=sys.stderr, flush=True)
    return summarise(rows)


def summarise(rows: list[dict]) -> dict:
    rng = np.random.default_rng(0)
    col = {k: np.array([r[k] for r in rows]) for k in rows[0] if k != "ms"}
    veg = col["veg"].astype(bool)
    methods = ("thali", "menu_only", "menu_addons")

    def ci(a, b):
        mean, lo, hi = v1.paired_ci(a, b, rng)
        return {"mean": mean, "lo": lo, "hi": hi}

    vs_thali = ci(col["menu_addons"], col["thali"])
    vs_menu = ci(col["menu_addons"], col["menu_only"])
    times = np.array([r["ms"] for r in rows if r["ms"] is not None])
    p95 = float(np.percentile(times, 95))
    rule = {
        "beats_thali_by_10": vs_thali["mean"] >= 10.0 and vs_thali["lo"] > 0,
        "addons_at_meals_help": vs_menu["lo"] > 0,
        "p95_ms_at_most_500": p95 <= 500.0,
    }
    return {
        "n": len(rows),
        "n_veg": int(veg.sum()),
        "success_pct": {
            m: {
                "all": float(col[m].mean() * 100),
                "veg": float(col[m][veg].mean() * 100),
                "non_veg": float(col[m][~veg].mean() * 100),
            }
            for m in methods
        },
        "menu_addons_minus_thali": vs_thali,
        "menu_addons_minus_menu_only": vs_menu,
        "protein_ratio_mean": {
            "thali": float(col["thali_protein"].mean()),
            "menu_addons": float(col["menu_addons_protein"].mean()),
        },
        "addons_per_day_mean": float(col["addons"].mean()),
        "addons_at_main_meals_mean": float(col["addons_main_meals"].mean()),
        "share_no_addons_at_main_meals_pct": float((col["addons_main_meals"] == 0).mean() * 100),
        "planner_ms": {"p50": float(np.percentile(times, 50)), "p95": p95},
        "ship_rule": rule,
        "ship": rule["beats_thali_by_10"] and rule["p95_ms_at_most_500"],
        "addons_at_meals_ship": rule["addons_at_meals_help"],
    }


def write_markdown(s: dict, path: Path) -> None:
    r = s["success_pct"]
    f = lambda d: f"{d['mean']:+.1f} points (95% CI {d['lo']:+.1f} to {d['hi']:+.1f})"  # noqa: E731
    label = {
        "thali": "Scaled thali (baseline)",
        "menu_only": "Menu, add-ons at the snack only",
        "menu_addons": "Menu + add-ons (ships)",
    }
    lines = [
        "# Mess mode: fresh simulation results",
        "",
        f"{s['n']} simulated students ({s['n_veg']} vegetarian; seeds 31,000-31,999, run 2 after deviation 1), "
        f"evaluated at commit `{s['commit']}`. Protocol: [MESS_PROTOCOL.md](../MESS_PROTOCOL.md). Success = kcal "
        "within 5%, protein at least 90% and fat at most 115% of target. Menus are simulated, not surveyed.",
        "",
        "| Method | All | Vegetarian | Non-vegetarian |",
        "|---|---|---|---|",
        *[
            f"| {label[m]} | {r[m]['all']:.1f}% | {r[m]['veg']:.1f}% | {r[m]['non_veg']:.1f}% |"
            for m in ("thali", "menu_only", "menu_addons")
        ],
        "",
        f"- Menu + add-ons minus scaled thali: {f(s['menu_addons_minus_thali'])}.",
        f"- Menu + add-ons minus add-ons at the snack only: {f(s['menu_addons_minus_menu_only'])}.",
        f"- Protein as a share of target: thali {s['protein_ratio_mean']['thali']:.0%}, menu + add-ons "
        f"{s['protein_ratio_mean']['menu_addons']:.0%}.",
        f"- Add-ons per day: {s['addons_per_day_mean']:.2f} ({s['addons_at_main_meals_mean']:.2f} at breakfast, "
        f"lunch or dinner; the snack is always add-ons); {s['share_no_addons_at_main_meals_pct']:.1f}% of days "
        "need none at main meals.",
        f"- Planner time: p50 {s['planner_ms']['p50']:.0f} ms, p95 {s['planner_ms']['p95']:.0f} ms.",
        "",
        "Ship rule: "
        + ", ".join(f"{k} = {v}" for k, v in s["ship_rule"].items())
        + f". **Mess mode ships = {s['ship']}; add-ons at main meals ship = {s['addons_at_meals_ship']}.**",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=sorted(SEED_SETS), default="dev")
    args = ap.parse_args()
    s = evaluate(SEED_SETS[args.set], args.set)
    s["commit"] = v1.commit()
    s["set"] = args.set
    print(json.dumps(s, indent=2))
    if args.set == "fresh":
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "mess_eval.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
        write_markdown(s, RESULTS / "mess_eval.md")


if __name__ == "__main__":
    main()
