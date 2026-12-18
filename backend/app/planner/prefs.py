"""Learning which planned foods a person keeps and which they swap out (eval/WEEK_PLAN_PROTOCOL.md, part B).

Each food has a Beta(1 + kept, 1 + swapped) belief about the chance the person keeps it when it is planned. When
a week is planned, a food costs ``w_pref x (0.5 - theta)`` extra (a bonus when theta is above one half), where
theta is:

* ``none``: 0.5 for every food (a constant, so plans don't change);
* ``greedy``: the posterior mean;
* ``thompson``: one draw from the Beta per food per week, so foods the planner knows little about still get tried.

Signals: a dish swapped out of a plan counts as swapped; a planned dish whose day has passed without a swap
counts as kept.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping

METHODS = ("none", "greedy", "thompson")


def theta(kept: int, swapped: int, method: str, rng: random.Random | None = None) -> float:
    if method == "none":
        return 0.5
    if method == "greedy":
        return (1 + kept) / (2 + kept + swapped)
    if method == "thompson":
        return (rng or random).betavariate(1 + kept, 1 + swapped)
    raise ValueError(method)


def penalties(
    keys: Iterable[str],
    counts: Mapping[str, tuple[int, int]],
    method: str,
    w_pref: float,
    rng: random.Random | None = None,
) -> dict[str, float]:
    """Extra planning penalty per food key; ``counts`` maps key -> (kept, swapped). Keys are drawn in sorted
    order so a seeded ``rng`` gives the same draws whatever order they arrive in."""
    out = {}
    for key in sorted(set(keys)):
        kept, swapped = counts.get(key, (0, 0))
        out[key] = w_pref * (0.5 - theta(kept, swapped, method, rng))
    return out
