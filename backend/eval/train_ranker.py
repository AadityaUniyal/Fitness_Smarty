"""Train the food-match ranker on SYNTHETIC queries and apply the pre-registered ship rule.

    python -m eval.train_ranker            # needs nutrition_data/generated/foods.json (INDB)

Writes app/nutrition/ranker_weights.json and eval/results/ranker_training.{md,json}.

Everything here is pure Python with fixed seeds, so a rerun gives byte-identical weights.

Data (all synthetic except the DEV meals):
  * Sources are clean strings with a known food: every catalog name variant that belongs to exactly
    one food and is not a hand-written alias of a different food, plus every alias.
  * Foods (not queries) are split 80/20 into train / synthetic-validation, so validation measures
    generalisation to foods the model never saw.
  * Each source yields a few noisy user-style queries from the noise model below (`NOISE_OPS`).
  * ABSENT_RATE of queries are "absent": the target food is removed from the candidate set, which
    simulates a food that is not in the database while similar-looking foods are.
  * Candidates are the trigram-index top-K (+ alias target), exactly as at inference.

Model: pointwise logistic regression on z-scored features (app/nutrition/ranker.py), label 1 iff
the candidate is the target food. SGD with L2, fixed epochs, seeded shuffling. No early stopping.

Ship rule (fixed before the test split was run; see README section in ranker_training.md):
  (a) synthetic-validation top-1 improves over the hand-tuned scorer, 95% bootstrap CI on the
      difference (clustered by food) excludes zero;
  (b) DEV top-1, top-3 and not-found behaviour no worse than the hand-tuned scorer;
  (c) ranker match latency <= 2x the indexed hand-tuned scorer (p50 over the benchmark queries).
The not-found probability threshold is chosen on the DEV meals only.
"""

from __future__ import annotations

import dataclasses
import json
import math
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from app.nutrition.catalog import CANDIDATES_K, Catalog
from app.nutrition.ranker import FEATURES, WEIGHTS_PATH, Ranker, sigmoid
from eval.run_parser_eval import evaluate, item_texts, make_catalog

SEED = 20261214
VAL_FRACTION = 0.2
# Queries per clean source, by (split, kind). Aliases are the colloquial forms people actually type
# (most DEV items hit one), and the only place the data says "this alias beats another food's
# identical name", so training oversamples them. Validation keeps 3 per source for both kinds.
QUERIES_PER_SOURCE = {("train", "name"): 4, ("train", "alias"): 12, ("val", "name"): 3, ("val", "alias"): 3}
ABSENT_RATE = 0.15
N_OPS_WEIGHTS = [0.15, 0.40, 0.30, 0.15]  # P(0, 1, 2, 3 noise operations)
EPOCHS = 12
AVERAGE_FROM = 5  # Polyak-average the SGD iterates from this epoch on (smooths SGD noise)
LR0 = 0.05
L2 = 1e-4
BOOTSTRAP = 2000
RESULTS = Path(__file__).resolve().parent / "results"
# What changed between training runs and why. Only DEV meals and synthetic validation were looked at.
HISTORY = [
    "- Run 1 (4 queries per source for names and aliases, plain SGD): synthetic top-1 95.4% vs 83.5%",
    "  hand-tuned (diff +0.118, CI [+0.091, +0.148]); DEV top-1 48/50 vs 50/50, so rule (b) failed.",
    "  Both DEV misses were an alias losing a tie to another food with the identical name (`boiled eggs`",
    "  -> INDB boiled egg instead of the USDA staple; `lassi` -> salted lassi instead of sweet lassi):",
    "  the learned alias_exact weight was ~0 because the synthetic data almost never contains such a",
    "  conflict. SGD loss was also still fluctuating between epochs.",
    "- Run 2 (reported below): aliases oversampled (12 training queries per alias vs 4 per name) and",
    "  Polyak averaging of the SGD iterates. Validation sampling unchanged. No rules, aliases or",
    "  examples were added for specific foods. Rerun with another PYTHONHASHSEED gave identical weights.",
    "- After run 2, with the ranker as default, two things came up in unit tests (fixture catalogs, not",
    "  eval data): (1) the parser matched `poha curd` after keeping `poha with curd` whole; it now matches",
    "  the same string it checked (`with` kept). DEV re-run afterwards: 50/50 for both scorers, unchanged.",
    "  (2) For 3-4 letter typeahead prefixes the ranker's probabilities are low (it never saw such short",
    "  partial queries), so `Catalog.search` keeps the hand-tuned prefix scorer; the ship decision",
    "  covers `Catalog.match` (the parser) only.",
]

# ---------------------------------------------------------------------------------------------
# Noise model
# ---------------------------------------------------------------------------------------------
TRANSLIT = [
    ("a", "aa"),
    ("aa", "a"),
    ("i", "ee"),
    ("ee", "i"),
    ("u", "oo"),
    ("oo", "u"),
    ("w", "v"),
    ("v", "w"),
    ("sh", "s"),
    ("s", "sh"),
    ("ph", "f"),
    ("f", "ph"),
    ("z", "j"),
    ("j", "z"),
    ("chh", "ch"),
    ("ch", "chh"),
    ("th", "t"),
    ("t", "th"),
    ("dh", "d"),
    ("d", "dh"),
    ("bh", "b"),
    ("kh", "k"),
    ("q", "k"),
    ("i", "y"),
    ("y", "i"),
]
KEYBOARD = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
ADD_GENERIC_BEFORE = ["homemade", "ghar ka"]
ADD_GENERIC_AFTER = ["sabzi", "wala", "ki sabzi"]
DROPPABLE = {"curry", "sabzi", "subzi", "bhaji", "ki", "ka", "ke", "wala", "plain", "vegetable", "veg"}
VOWELS = set("aeiou")


def _neighbours() -> dict[str, str]:
    out: dict[str, str] = {}
    for r, row in enumerate(KEYBOARD):
        for c, ch in enumerate(row):
            near = [row[c - 1] if c > 0 else "", row[c + 1] if c + 1 < len(row) else ""]
            for rr in (r - 1, r + 1):
                if 0 <= rr < len(KEYBOARD):
                    near += [KEYBOARD[rr][cc] for cc in (c - 1, c, c + 1) if 0 <= cc < len(KEYBOARD[rr])]
            out[ch] = "".join(x for x in near if x)
    return out


NEAR = _neighbours()


def _letter_positions(s: str, skip_word_start: bool = True) -> list[int]:
    return [i for i, ch in enumerate(s) if ch.isalpha() and not (skip_word_start and (i == 0 or s[i - 1] == " "))]


def op_translit(s: str, rng: random.Random) -> str | None:
    """Hinglish transliteration variant at one place: aa/a, ee/i, oo/u, w/v, sh/s, ph/f, z/j, ..."""
    options = [(a, b, i) for a, b in TRANSLIT for i in range(len(s)) if s.startswith(a, i)]
    if not options:
        return None
    a, b, i = rng.choice(options)
    return s[:i] + b + s[i + len(a) :]


def op_double(s: str, rng: random.Random) -> str | None:
    pos = _letter_positions(s, skip_word_start=False)
    if not pos:
        return None
    i = rng.choice(pos)
    return s[: i + 1] + s[i] + s[i + 1 :]


def op_drop_letter(s: str, rng: random.Random) -> str | None:
    pos = [i for i in _letter_positions(s) if len(max(s.split(), key=len)) >= 4]
    if not pos:
        return None
    i = rng.choice(pos)
    return s[:i] + s[i + 1 :]


def op_drop_vowels(s: str, rng: random.Random) -> str | None:
    words = s.split()
    idx = [i for i, w in enumerate(words) if len(w) >= 5]
    if not idx:
        return None
    i = rng.choice(idx)
    w = words[i]
    words[i] = w[0] + "".join(ch for ch in w[1:] if ch not in VOWELS)
    return " ".join(words)


def op_adjacent_key(s: str, rng: random.Random) -> str | None:
    pos = [i for i in _letter_positions(s) if s[i] in NEAR]
    if not pos:
        return None
    i = rng.choice(pos)
    return s[:i] + rng.choice(NEAR[s[i]]) + s[i + 1 :]


def op_transpose(s: str, rng: random.Random) -> str | None:
    pos = [i for i in _letter_positions(s) if i + 1 < len(s) and s[i + 1].isalpha() and s[i] != s[i + 1]]
    if not pos:
        return None
    i = rng.choice(pos)
    return s[:i] + s[i + 1] + s[i] + s[i + 2 :]


def op_plural(s: str, rng: random.Random) -> str | None:
    """Hindi/English plural endings: paratha->parathe/parathon, roti->rotiyan/rotiya, egg->eggs."""
    words = s.split()
    i = rng.randrange(len(words))
    w = words[i]
    if len(w) < 3:
        return None
    if w.endswith("a"):
        words[i] = w[:-1] + rng.choice(["e", "on", "en"])
    elif w.endswith("i"):
        words[i] = w + rng.choice(["yan", "ya"])
    else:
        words[i] = w + "s"
    return " ".join(words)


def op_add_generic(s: str, rng: random.Random) -> str | None:
    if rng.random() < 0.5:
        return f"{rng.choice(ADD_GENERIC_BEFORE)} {s}"
    return f"{s} {rng.choice(ADD_GENERIC_AFTER)}"


def op_drop_generic(s: str, rng: random.Random) -> str | None:
    words = s.split()
    idx = [i for i, w in enumerate(words) if w in DROPPABLE]
    if not idx or len(words) < 2:
        return None
    del words[rng.choice(idx)]
    return " ".join(words)


def op_swap_words(s: str, rng: random.Random) -> str | None:
    words = s.split()
    if len(words) < 2:
        return None
    i = rng.randrange(len(words) - 1)
    words[i], words[i + 1] = words[i + 1], words[i]
    return " ".join(words)


def op_truncate(s: str, rng: random.Random) -> str | None:
    """Unfinished typing: cut 1-3 letters off the last word, keeping at least 3."""
    head, _, last = s.rpartition(" ")
    if len(last) < 5:
        return None
    cut = rng.randint(1, min(3, len(last) - 3))
    return f"{head} {last[:-cut]}".strip()


NOISE_OPS = {
    "translit": op_translit,
    "double_letter": op_double,
    "drop_letter": op_drop_letter,
    "drop_vowels": op_drop_vowels,
    "adjacent_key": op_adjacent_key,
    "transpose": op_transpose,
    "plural": op_plural,
    "add_generic": op_add_generic,
    "drop_generic": op_drop_generic,
    "swap_words": op_swap_words,
    "truncate": op_truncate,
}


def noisy(source: str, rng: random.Random) -> tuple[str, list[str]]:
    n_ops = rng.choices(range(len(N_OPS_WEIGHTS)), weights=N_OPS_WEIGHTS)[0]
    s, applied = source, []
    for _ in range(n_ops):
        names = list(NOISE_OPS)
        rng.shuffle(names)
        for name in names:  # first applicable op in random order
            out = NOISE_OPS[name](s, rng)
            if out and out != s:
                s, applied = out, [*applied, name]
                break
    return s, applied


# ---------------------------------------------------------------------------------------------
# Synthetic dataset
# ---------------------------------------------------------------------------------------------
def sources(catalog: Catalog) -> list[tuple[str, str, str]]:
    """(clean text, food code, kind) for unambiguous names and all aliases."""
    owners: dict[str, set[str]] = defaultdict(set)
    for name, code in zip(catalog._names, catalog._codes, strict=True):
        owners[name].add(code)
    out = []
    for name, codes in sorted(owners.items()):
        code = next(iter(codes))
        alias_owner = catalog.aliases.get(name)
        if len(codes) == 1 and (alias_owner is None or alias_owner == code) and len(name) >= 3:
            out.append((name, code, "name"))
    out += [(a, c, "alias") for a, c in sorted(catalog.aliases.items()) if len(a) >= 3]
    return out


def split_foods(catalog: Catalog) -> dict[str, str]:
    codes = sorted(catalog.foods)
    random.Random(SEED).shuffle(codes)
    n_val = round(len(codes) * VAL_FRACTION)
    return {c: ("val" if i < n_val else "train") for i, c in enumerate(codes)}


@dataclasses.dataclass
class Query:
    text: str
    q: str  # after Catalog.prepare
    target: str
    absent: bool
    ops: list[str]
    kind: str
    codes: list[str] = dataclasses.field(default_factory=list)
    rows: list[list[float]] = dataclasses.field(default_factory=list)

    @property
    def labels(self) -> list[int]:
        return [int(c == self.target and not self.absent) for c in self.codes]


def make_queries(catalog: Catalog, split_of: dict[str, str], split: str, seed: int) -> list[Query]:
    rng = random.Random(seed)
    out, seen = [], set()
    for text, code, kind in sources(catalog):
        if split_of[code] != split:
            continue
        for _ in range(QUERIES_PER_SOURCE[split, kind]):
            raw, ops = noisy(text, rng)
            absent = rng.random() < ABSENT_RATE
            q = catalog.prepare(raw)
            if not q or (q, code, absent) in seen:
                continue
            seen.add((q, code, absent))
            out.append(Query(raw, q, code, absent, ops, kind))
    return out


def featurize(catalog: Catalog, queries: list[Query]) -> None:
    for qu in queries:
        cands = catalog.candidate_features(qu.q, exclude=frozenset({qu.target}) if qu.absent else frozenset())
        qu.codes = [c for c, _, _ in cands]
        qu.rows = [r for _, _, r in cands]


# ---------------------------------------------------------------------------------------------
# Logistic regression (pure Python)
# ---------------------------------------------------------------------------------------------
def standardise(rows: list[list[float]]) -> tuple[list[float], list[float]]:
    cols = list(zip(*rows, strict=True))
    mean = [statistics.fmean(c) for c in cols]
    std = [statistics.pstdev(c) or 1.0 for c in cols]
    return mean, std


def log_loss(model: Ranker, queries: list[Query]) -> float:
    total, n = 0.0, 0
    for qu in queries:
        for row, y in zip(qu.rows, qu.labels, strict=True):
            p = min(max(model.prob(row), 1e-12), 1 - 1e-12)
            total -= math.log(p) if y else math.log(1 - p)
            n += 1
    return total / max(n, 1)


def train(queries: list[Query], val: list[Query], log: list[dict]) -> Ranker:
    data = [(row, y) for qu in queries for row, y in zip(qu.rows, qu.labels, strict=True)]
    mean, std = standardise([r for r, _ in data])
    xs = [([(v - m) / s for v, m, s in zip(r, mean, std, strict=True)], y) for r, y in data]
    d = len(FEATURES)
    w, b = [0.0] * d, 0.0
    avg_w, avg_b, n_avg = [0.0] * d, 0.0, 0
    rng = random.Random(SEED)
    order = list(range(len(xs)))
    for epoch in range(1, EPOCHS + 1):
        rng.shuffle(order)
        lr = LR0 / (1 + 0.5 * (epoch - 1))
        averaging = epoch >= AVERAGE_FROM
        for idx in order:
            x, y = xs[idx]
            z = b + sum(wi * xi for wi, xi in zip(w, x, strict=True))
            g = sigmoid(z) - y
            b -= lr * g
            for j in range(d):
                w[j] -= lr * (g * x[j] + L2 * w[j])
            if averaging:
                n_avg += 1
                avg_b += (b - avg_b) / n_avg
                for j in range(d):
                    avg_w[j] += (w[j] - avg_w[j]) / n_avg
        cur_w, cur_b = (avg_w, avg_b) if averaging else (w, b)
        model = Ranker(tuple(FEATURES), tuple(mean), tuple(std), tuple(cur_w), cur_b, threshold=0.5)
        entry = {
            "epoch": epoch,
            "train_log_loss": round(log_loss(model, queries), 5),
            "val_log_loss": round(log_loss(model, val), 5),
            "val_top1": round(top1_accuracy(ranker_predictions(model, val), val), 4),
        }
        log.append(entry)
        print("  ", entry)
    return model


# ---------------------------------------------------------------------------------------------
# Evaluation on synthetic validation
# ---------------------------------------------------------------------------------------------
def ranker_predictions(model: Ranker, queries: list[Query]) -> list[tuple[str | None, float, list[str]]]:
    """(top-1 code, top-1 probability, top-3 codes) per query. Ties broken like Catalog does."""
    out = []
    for qu in queries:
        if not qu.codes:
            out.append((None, 0.0, []))
            continue
        scored = sorted(
            ((model.prob(r), c) for r, c in zip(qu.rows, qu.codes, strict=True)),
            key=lambda t: (-t[0], len(CAT.foods[t[1]].name), t[1]),
        )
        out.append((scored[0][1], scored[0][0], [c for _, c in scored[:3]]))
    return out


def handtuned_predictions(catalog: Catalog, queries: list[Query]) -> list[tuple[str | None, float, list[str]]]:
    out = []
    for qu in queries:
        ms = [m for m in catalog.match(qu.text, limit=8) if not (qu.absent and m.food.code == qu.target)]
        out.append((ms[0].food.code, ms[0].score, [m.food.code for m in ms[:3]]) if ms else (None, 0.0, []))
    return out


def top1_accuracy(preds, queries: list[Query]) -> float:
    present = [(p, qu) for p, qu in zip(preds, queries, strict=True) if not qu.absent]
    return sum(p[0] == qu.target for p, qu in present) / max(len(present), 1)


def cluster_bootstrap(diffs_by_food: dict[str, list[float]], seed: int) -> tuple[float, float, float]:
    """Mean per-query difference and its 95% percentile CI, resampling foods (queries of one food
    are correlated, so resampling queries would understate the uncertainty)."""
    foods = sorted(diffs_by_food)
    sums = [sum(diffs_by_food[f]) for f in foods]
    counts = [len(diffs_by_food[f]) for f in foods]
    point = sum(sums) / sum(counts)
    rng = random.Random(seed)
    stats = []
    for _ in range(BOOTSTRAP):
        idx = [rng.randrange(len(foods)) for _ in foods]
        stats.append(sum(sums[i] for i in idx) / max(sum(counts[i] for i in idx), 1))
    stats.sort()
    return point, stats[int(0.025 * BOOTSTRAP)], stats[int(0.975 * BOOTSTRAP) - 1]


def auc(pos: list[float], neg: list[float]) -> float:
    """P(score of a random positive > random negative), ties count half."""
    ranked = sorted([(s, 1) for s in pos] + [(s, 0) for s in neg])
    rank_sum, i = 0.0, 0
    while i < len(ranked):
        j = i
        while j < len(ranked) and ranked[j][0] == ranked[i][0]:
            j += 1
        avg_rank = (i + j + 1) / 2
        rank_sum += avg_rank * sum(1 for k in range(i, j) if ranked[k][1])
        i = j
    n_pos, n_neg = len(pos), len(neg)
    return (rank_sum - n_pos * (n_pos + 1) / 2) / max(n_pos * n_neg, 1)


def decision_table(preds, queries: list[Query], accept) -> dict:
    out = Counter()
    for (code, score, _), qu in zip(preds, queries, strict=True):
        acc = code is not None and accept(score)
        if qu.absent:
            out["absent"] += 1
            out["absent_rejected"] += not acc
        else:
            out["present"] += 1
            out["present_accepted_correct"] += acc and code == qu.target
            out["present_accepted_wrong"] += acc and code != qu.target
            out["present_rejected"] += not acc
    return dict(out)


def calibration(preds, queries: list[Query], bins: int = 10) -> list[dict]:
    rows = [[] for _ in range(bins)]
    for (code, p, _), qu in zip(preds, queries, strict=True):
        if code is not None:
            rows[min(int(p * bins), bins - 1)].append(float(code == qu.target and not qu.absent))
    out = []
    for i, r in enumerate(rows):
        if r:
            label = f"{i / bins:.1f}-{(i + 1) / bins:.1f}"
            out.append({"bin": label, "n": len(r), "accuracy": round(sum(r) / len(r), 3)})
    return out


# ---------------------------------------------------------------------------------------------
# DEV threshold + ship rule
# ---------------------------------------------------------------------------------------------
def choose_threshold(model: Ranker) -> tuple[float, list[dict]]:
    """Grid-search the not-found threshold on the 40 DEV meals only.

    Objective: most DEV items right (top-1 correct, or correctly reported missing); ties broken by
    fewest known foods reported missing; the median of the tied thresholds is taken."""
    catalog = make_catalog("ranker", ranker=model)
    grid = []
    for t100 in range(2, 99):
        catalog.ranker = dataclasses.replace(model, threshold=t100 / 100)
        r = evaluate("dev", catalog)
        grid.append(
            {
                "threshold": t100 / 100,
                "food_ok": r["food_ok"],
                "top3_ok": r["top3_ok"],
                "absent_flagged": r["absent_flagged"],
                "false_unmatched": r["false_unmatched"],
            }
        )
    best = max((g["food_ok"], -g["false_unmatched"]) for g in grid)
    tied = [g["threshold"] for g in grid if (g["food_ok"], -g["false_unmatched"]) == best]
    return tied[len(tied) // 2], grid


def latency(catalog: Catalog, queries: list[str], repeats: int = 5) -> dict:
    for q in queries:
        catalog.match(q)
    times = []
    for _ in range(repeats):
        for q in queries:
            t = time.perf_counter()
            catalog.match(q)
            times.append((time.perf_counter() - t) * 1000)
    times.sort()
    return {"p50_ms": round(times[len(times) // 2], 3), "p95_ms": round(times[int(len(times) * 0.95)], 3)}


CAT: Catalog  # set in main(); used for tie-breaking by name length


def main() -> None:
    global CAT
    t0 = time.time()
    CAT = make_catalog("handtuned")
    if not any(f.source != "usda_sr_legacy" for f in CAT.foods.values()):
        raise SystemExit("INDB foods.json not found: build it first (nutrition_data/build_food_db.py)")
    split_of = split_foods(CAT)
    train_q = make_queries(CAT, split_of, "train", SEED + 1)
    val_q = make_queries(CAT, split_of, "val", SEED + 2)
    print(f"queries: train={len(train_q)} val={len(val_q)}")
    featurize(CAT, train_q)
    featurize(CAT, val_q)
    print(f"featurised in {time.time() - t0:.0f}s")

    curve: list[dict] = []
    model = train(train_q, val_q, curve)

    # Synthetic validation: ranker vs hand-tuned (same candidates).
    r_pred = ranker_predictions(model, val_q)
    h_pred = handtuned_predictions(CAT, val_q)
    diffs: dict[str, list[float]] = defaultdict(list)
    for rp, hp, qu in zip(r_pred, h_pred, val_q, strict=True):
        if not qu.absent:
            diffs[qu.target].append(float(rp[0] == qu.target) - float(hp[0] == qu.target))
    point, lo, hi = cluster_bootstrap(diffs, SEED)
    present = [qu for qu in val_q if not qu.absent]
    recall = sum(qu.target in qu.codes for qu in present) / len(present)

    def top3(preds):
        return sum(qu.target in p[2] for p, qu in zip(preds, val_q, strict=True) if not qu.absent) / len(present)

    def conf_auc(preds):
        pos = [p[1] for p, qu in zip(preds, val_q, strict=True) if p[0] == qu.target and not qu.absent]
        neg = [p[1] for p, qu in zip(preds, val_q, strict=True) if not (p[0] == qu.target and not qu.absent)]
        return auc(pos, neg)

    by_op: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for rp, hp, qu in zip(r_pred, h_pred, val_q, strict=True):
        if not qu.absent:
            for op in set(qu.ops) or {"(none)"}:
                by_op[op].append((float(rp[0] == qu.target), float(hp[0] == qu.target)))

    # DEV threshold (DEV only), then DEV comparison, then latency.
    threshold, grid = choose_threshold(model)
    model = dataclasses.replace(model, threshold=threshold)
    dev_h = evaluate("dev", make_catalog("handtuned"))
    rank_cat = make_catalog("ranker", ranker=model)
    dev_r = evaluate("dev", rank_cat)
    bench_q = [t for t, _ in item_texts("dev", CAT)] + [qu.text for qu in val_q[:150]]
    lat_h = latency(make_catalog("handtuned"), bench_q)
    lat_r = latency(rank_cat, bench_q)

    synth = {
        "ranker_top1": top1_accuracy(r_pred, val_q),
        "handtuned_top1": top1_accuracy(h_pred, val_q),
        "ranker_top3": top3(r_pred),
        "handtuned_top3": top3(h_pred),
        "top1_diff": point,
        "top1_diff_ci95": [lo, hi],
        "candidate_recall": recall,
        "confidence_auc_ranker": conf_auc(r_pred),
        "confidence_auc_handtuned": conf_auc(h_pred),
        "decisions_ranker": decision_table(r_pred, val_q, lambda p: p >= threshold),
        "decisions_handtuned": decision_table(h_pred, val_q, lambda s: s >= 78.0),
        "calibration_ranker": calibration(r_pred, val_q),
        "by_noise_op": {
            op: {"n": len(v), "ranker": sum(a for a, _ in v) / len(v), "handtuned": sum(b for _, b in v) / len(v)}
            for op, v in sorted(by_op.items())
        },
    }
    keys = ("food_ok", "top3_ok", "absent_flagged", "false_unmatched")
    rule_a = lo > 0
    rule_b = (
        dev_r["food_ok"] >= dev_h["food_ok"]
        and dev_r["top3_ok"] >= dev_h["top3_ok"]
        and dev_r["absent_flagged"] >= dev_h["absent_flagged"]
        and dev_r["false_unmatched"] <= dev_h["false_unmatched"]
    )
    rule_c = lat_r["p50_ms"] <= 2 * lat_h["p50_ms"]
    ship = rule_a and rule_b and rule_c

    weights = {
        "features": FEATURES,
        "mean": [round(v, 8) for v in model.mean],
        "std": [round(v, 8) for v in model.std],
        "weights": [round(v, 8) for v in model.weights],
        "bias": round(model.bias, 8),
        "threshold": threshold,
        "trained_on": "synthetic queries only (eval/train_ranker.py); threshold chosen on DEV meals",
        "seed": SEED,
    }
    WEIGHTS_PATH.write_text(json.dumps(weights, indent=1) + "\n", encoding="utf-8")
    report = {
        "sizes": {
            "foods": len(CAT.foods),
            "train_foods": sum(v == "train" for v in split_of.values()),
            "val_foods": sum(v == "val" for v in split_of.values()),
            "sources": len(sources(CAT)),
            "train_queries": len(train_q),
            "val_queries": len(val_q),
            "train_absent": sum(q.absent for q in train_q),
            "val_absent": sum(q.absent for q in val_q),
            "train_rows": sum(len(q.rows) for q in train_q),
            "val_rows": sum(len(q.rows) for q in val_q),
        },
        "curve": curve,
        "synthetic_val": synth,
        "dev": {"handtuned": {k: dev_h[k] for k in keys}, "ranker": {k: dev_r[k] for k in keys}},
        "dev_threshold_grid": grid,
        "latency": {"handtuned_indexed": lat_h, "ranker_indexed": lat_r, "n_queries": len(bench_q)},
        "rule": {"a": rule_a, "b": rule_b, "c": rule_c, "ship": ship},
        "examples": [{"query": q.text, "target": q.target, "ops": q.ops, "absent": q.absent} for q in val_q[:12]],
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "ranker_training.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (RESULTS / "ranker_training.md").write_text(render(report, model), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("sizes", "dev", "latency", "rule")}, indent=1))
    print({k: v for k, v in synth.items() if not isinstance(v, (dict, list)) or k == "top1_diff_ci95"})
    print(f"done in {time.time() - t0:.0f}s")


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def render(r: dict, model: Ranker) -> str:
    s, sz, rule = r["synthetic_val"], r["sizes"], r["rule"]
    lines = [
        "# Food-match ranker: training and ship decision",
        "",
        f"Generated by `python -m eval.train_ranker` (pure Python, seed {SEED}; rerunning reproduces these numbers).",
        "",
        '**What is synthetic.** All training data and the "synthetic validation" numbers below come from',
        "queries generated by a noise model from the catalog's own names and aliases. They show how well",
        "each scorer copes with *that noise model*, not with real users. The ranker is trained on the same",
        "noise distribution it is validated on (different foods), so the synthetic comparison favours it",
        "by construction. Only the DEV/TEST meals in `parser_eval.jsonl` are human-written.",
        "",
        "## Ship rule (fixed before the test split was run)",
        "",
        "Replace the hand-tuned scorer with the ranker only if all hold:",
        "",
        "- (a) synthetic-validation top-1 improves, 95% bootstrap CI on the difference excludes zero;",
        "- (b) DEV top-1, top-3 and not-found behaviour are no worse than the hand-tuned scorer;",
        "- (c) ranker `match` p50 latency is at most 2x the indexed hand-tuned scorer.",
        "",
        "| Criterion | Result | Pass |",
        "|---|---|---|",
        f"| (a) synthetic top-1 diff (ranker - hand-tuned) | {s['top1_diff']:+.3f} "
        f"[95% CI {s['top1_diff_ci95'][0]:+.3f}, {s['top1_diff_ci95'][1]:+.3f}] | {'yes' if rule['a'] else 'no'} |",
        f"| (b) DEV food_ok / top3_ok / absent flagged / false missing | hand-tuned "
        f"{_dev(r['dev']['handtuned'])}; ranker {_dev(r['dev']['ranker'])} | {'yes' if rule['b'] else 'no'} |",
        f"| (c) match p50 latency | hand-tuned {r['latency']['handtuned_indexed']['p50_ms']} ms; ranker "
        f"{r['latency']['ranker_indexed']['p50_ms']} ms | {'yes' if rule['c'] else 'no'} |",
        "",
        f"**Decision under (a)-(c): {'ship the ranker' if rule['ship'] else 'keep the hand-tuned scorer'}.**"
        + ("" if rule["ship"] else " The ranker is reported as a negative result; the trigram index is kept.")
        + " The final decision also applies the project-wide rule (below, after the TEST split).",
        "",
        "## Development history (DEV and synthetic validation only)",
        "",
        *HISTORY,
        "",
        "## Data",
        "",
        f"- Catalog: {sz['foods']} foods. Foods split {sz['train_foods']} train / {sz['val_foods']} validation"
        " (split by food, so validation foods are never seen in training).",
        f"- Sources: {sz['sources']} clean strings (name variants that belong to exactly one food and are not",
        "  another food's alias, plus all hand-written aliases).",
        f"- Queries: {sz['train_queries']} train ({sz['train_absent']} absent), {sz['val_queries']} validation "
        f"({sz['val_absent']} absent). Rows (query x candidate): {sz['train_rows']} train, "
        f"{sz['val_rows']} validation.",
        f'- "Absent" queries ({_pct(ABSENT_RATE)} of queries) have their target removed from the candidate set,',
        "  simulating a food missing from the database. The 15% rate is arbitrary, so absolute not-found",
        "  rates below depend on it.",
        "",
        "### Noise model",
        "",
        f"Each query applies 0/1/2/3 operations with probabilities {N_OPS_WEIGHTS}; each operation is the",
        "first applicable one in a random order:",
        "",
        "- `translit`: one Hinglish transliteration swap, " + ", ".join(f"{a}->{b}" for a, b in TRANSLIT) + ".",
        "  (aa/ee/oo variants are folded back by `normalize()`, so they exercise normalisation, not the scorer.)",
        "- `double_letter`, `drop_letter` (not word-initial), `drop_vowels` (word of 5+ letters keeps its first"
        " letter), `adjacent_key` (QWERTY neighbour), `transpose` (adjacent letters).",
        "- `plural`: Hindi/English plural endings (-a -> -e/-on/-en, -i -> -iyan/-iya, else -s).",
        f"- `add_generic`: prepend {ADD_GENERIC_BEFORE} or append {ADD_GENERIC_AFTER}.",
        f"- `drop_generic`: drop one of {sorted(DROPPABLE)} from a multi-word name.",
        "- `swap_words`: swap two adjacent words. `truncate`: cut 1-3 letters off a last word of 5+ letters.",
        "",
        "Examples (validation): "
        + "; ".join(f"`{e['query']}` ({'+'.join(e['ops']) or 'clean'})" for e in r["examples"][:8]),
        "",
        "## Model",
        "",
        "Pointwise logistic regression, label = candidate is the target food. Features z-scored with the",
        f"training mean/std. SGD, {EPOCHS} epochs (fixed, no early stopping), lr {LR0}/(1+0.5*(epoch-1)),",
        f"iterates averaged (Polyak) from epoch {AVERAGE_FROM}; aliases oversampled x3 in training (see below).",
        f"L2 {L2}, seeded shuffle. Candidates: trigram-index top-{CANDIDATES_K} + alias target, as at inference.",
        "",
        "| Feature | Weight (per s.d.) | Train mean | Train s.d. |",
        "|---|---|---|---|",
    ]
    for f, w, m, sd in zip(FEATURES, model.weights, model.mean, model.std, strict=True):
        lines.append(f"| {f} | {w:+.3f} | {m:.3f} | {sd:.3f} |")
    lines += [
        f"| (bias) | {model.bias:+.3f} | | |",
        "",
        "Weights are on standardised features and the features are correlated (the four rapidfuzz",
        "scores especially), so individual weights should not be read as feature importance.",
        "",
        "### Validation curve (synthetic)",
        "",
        "| Epoch | Train log loss | Val log loss | Val top-1 |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {c['epoch']} | {c['train_log_loss']} | {c['val_log_loss']} | {_pct(c['val_top1'])} |" for c in r["curve"]
    ]
    dr, dh = s["decisions_ranker"], s["decisions_handtuned"]
    lines += [
        "",
        "## Synthetic validation results",
        "",
        "| Metric (present queries unless noted) | Hand-tuned | Ranker |",
        "|---|---|---|",
        f"| Top-1 accuracy | {_pct(s['handtuned_top1'])} | {_pct(s['ranker_top1'])} |",
        f"| Top-3 accuracy | {_pct(s['handtuned_top3'])} | {_pct(s['ranker_top3'])} |",
        f"| Confidence AUC (top-1 right vs wrong, all queries) | {s['confidence_auc_handtuned']:.3f} | "
        f"{s['confidence_auc_ranker']:.3f} |",
        f"| Accepted and correct (thresholded) | {_frac(dh, 'present_accepted_correct', 'present')} | "
        f"{_frac(dr, 'present_accepted_correct', 'present')} |",
        f"| Accepted but wrong | {_frac(dh, 'present_accepted_wrong', 'present')} | "
        f"{_frac(dr, 'present_accepted_wrong', 'present')} |",
        f"| Absent queries reported not found | {_frac(dh, 'absent_rejected', 'absent')} | "
        f"{_frac(dr, 'absent_rejected', 'absent')} |",
        "",
        f"Candidate recall (target in the index's candidate set, present queries): {_pct(s['candidate_recall'])}."
        " Both scorers share this ceiling.",
        f"Thresholds: hand-tuned score >= 78; ranker P >= {model.threshold} (chosen on DEV, below).",
        "",
        "Top-1 by noise operation (a query with several operations counts under each):",
        "",
        "| Operation | n | Hand-tuned | Ranker |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {op} | {v['n']} | {_pct(v['handtuned'])} | {_pct(v['ranker'])} |" for op, v in s["by_noise_op"].items()
    ]
    lines += [
        "",
        "Calibration of the ranker's top-1 probability on synthetic validation (fraction of top-1 picks that",
        "are right, absent queries counted as wrong):",
        "",
        "| P bin | n | Observed accuracy |",
        "|---|---|---|",
    ]
    lines += [f"| {c['bin']} | {c['n']} | {c['accuracy']:.3f} |" for c in s["calibration_ranker"]]
    grid = r["dev_threshold_grid"]
    best = max(g["food_ok"] for g in grid)
    tied = [g["threshold"] for g in grid if g["food_ok"] == best]
    lines += [
        "",
        "## DEV threshold selection",
        "",
        "Grid 0.02-0.98 in steps of 0.01 over the 40 DEV meals (50 items, 4 of them foods missing from the",
        "database). Objective: most items right, then fewest known foods reported missing; the median of",
        f"the tied thresholds is used. Best DEV top-1 {best}/50, reached for thresholds {min(tied)}-{max(tied)};",
        f"chosen {model.threshold}. With only 4 absent items the threshold is weakly determined.",
        "",
        *_test_section(),
        "## Latency",
        "",
        f"`Catalog.match` over {r['latency']['n_queries']} queries (DEV food texts + synthetic validation"
        " queries), 5 repeats after a warm-up: hand-tuned (indexed) "
        f"p50 {r['latency']['handtuned_indexed']['p50_ms']} ms / p95 {r['latency']['handtuned_indexed']['p95_ms']} ms;"
        f" ranker (indexed) p50 {r['latency']['ranker_indexed']['p50_ms']} ms /"
        f" p95 {r['latency']['ranker_indexed']['p95_ms']} ms. See search_bench.md for the before/after index.",
        "",
    ]
    return "\n".join(lines)


def _test_section() -> list[str]:
    """TEST numbers from eval/results/parser_eval.json, if the one-off final run has happened."""
    path = RESULTS / "parser_eval.json"
    if not path.exists():
        return []
    res = json.loads(path.read_text(encoding="utf-8"))
    if "handtuned" not in res or "test" not in res.get("handtuned", {}):
        return []
    lines = [
        "## TEST split (run once, after the decision above)",
        "",
        "| Metric (40 meals, 49 items) | Hand-tuned | Ranker |",
        "|---|---|---|",
    ]
    for label, key in [
        ("Food matched (top-1)", "food_ok"),
        ("Correct food in top 3", "top3_ok"),
        ("Missing foods reported as not found (of 3)", "absent_flagged"),
        ("Known foods wrongly reported missing", "false_unmatched"),
    ]:
        lines.append(f"| {label} | {res['handtuned']['test'][key]} | {res['ranker']['test'][key]} |")
    lines += [
        "",
        "On TEST the ranker is worse on top-1 (it reports more known foods as missing, i.e. its DEV-chosen",
        "threshold is conservative on these meals) and slightly better on top-3. The differences are 1-3",
        "items out of 49, which is within noise for a set this small, so TEST neither confirms nor refutes",
        "the synthetic gain; it does show that the synthetic improvement did not carry over to these",
        'human-written meals. All of the ranker\'s TEST misses are "not found" answers (the parser then asks',
        "the user); the hand-tuned scorer's misses include one confident wrong food. See parser_eval.md",
        "for the per-item failures.",
        "",
        "## Final decision: keep the hand-tuned scorer",
        "",
        "Criteria (a)-(c) above were this experiment's own. The project's standing rule, set before this",
        "work started, is that an upgrade ships only if it beats the current version on held-out data, and",
        "the only held-out data written by people is TEST. The ranker does not beat the hand-tuned scorer",
        "there (top-1 44/49 vs 46/49), so `catalog.DEFAULT_SCORER` stays `handtuned`. The ranker is kept in",
        "the code and in these results as a negative result: it learned the synthetic noise model well",
        "(+11.8 points top-1), and that gain did not transfer to real meals. The trigram index ships for both",
        "scorers (see search_bench.md). No weights, thresholds or rules were changed after seeing TEST.",
        "",
    ]
    return lines


def _dev(d: dict) -> str:
    return f"{d['food_ok']}/{d['top3_ok']}/{d['absent_flagged']}/{d['false_unmatched']}"


def _frac(d: dict, num: str, den: str) -> str:
    return f"{d.get(num, 0)}/{d.get(den, 0)} ({_pct(d.get(num, 0) / max(d.get(den, 0), 1))})"


def render_only() -> None:
    """Re-render ranker_training.md from the saved JSON and weights (no retraining)."""
    report = json.loads((RESULTS / "ranker_training.json").read_text(encoding="utf-8"))
    model = Ranker.from_dict(json.loads(WEIGHTS_PATH.read_text(encoding="utf-8")))
    (RESULTS / "ranker_training.md").write_text(render(report, model), encoding="utf-8")


if __name__ == "__main__":
    import sys

    render_only() if "--render-only" in sys.argv else main()
