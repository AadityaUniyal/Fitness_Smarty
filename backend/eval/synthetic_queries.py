"""Seeded synthetic food queries for the search benchmark (eval/bench_search.py).

Sources are clean strings with a known food: every catalog name that belongs to exactly one food and is not a
hand-written alias of another food, plus every alias. Foods (not queries) are split 80/20, and each source yields
a few user-style noisy queries from the noise model below (transliteration swaps, dropped vowels, typos, plurals,
extra or missing words). ABSENT_RATE of queries are marked "absent" (the food should be reported as not found).

Pure Python with fixed seeds, so a rerun gives the same queries.
"""

from __future__ import annotations

import dataclasses
import random
from collections import defaultdict

from app.nutrition.catalog import Catalog

SEED = 20261214
VAL_FRACTION = 0.2
# Queries per clean source, by (split, kind). The benchmark uses the "val" split: 3 per source.
QUERIES_PER_SOURCE = {("train", "name"): 4, ("train", "alias"): 12, ("val", "name"): 3, ("val", "alias"): 3}
ABSENT_RATE = 0.15
N_OPS_WEIGHTS = [0.15, 0.40, 0.30, 0.15]  # P(0, 1, 2, 3 noise operations)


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
