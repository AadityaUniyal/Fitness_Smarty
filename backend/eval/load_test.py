"""Gentle load test of a running Smarty API: a read-mostly mix at concurrency 1, 5 and 10.

Run from backend/ (httpx is in requirements.txt):

    python -m eval.load_test --target https://smarty-api.onrender.com --label live-2026-12-18 \\
        --client-note "Windows laptop on home broadband in India"

    # against a local server: uvicorn app.main:app --port 8077, then
    python -m eval.load_test --target http://127.0.0.1:8077 --label local --requests-per-step 5

What it does:

1. Wakes the server: GET /health until it answers (up to 90 s, for a free Render instance that was asleep). The
   wake-up is not measured. The commit and food count from /health go into the results.
2. Signs in once with POST /api/auth/demo (a throwaway demo account, deleted by the server after 24 hours; the
   endpoint allows 3 a minute per IP), then makes today's meal plan once (POST /api/plan) so the plan GET reads a
   stored plan rather than returning 404.
3. For each concurrency step (1, 5, 10) sends the same number of requests, drawn in fixed proportions from
   ``MIX`` and shuffled with a fixed seed: today's log (30%), food search (25%), coach (20%), the day's plan (15%),
   /health (10%). The proportions are an assumption about how the app is used (the Today screen reloads the day
   after every meal, search runs while typing), not a measurement.
4. Reports p50, p95, p99 and the error rate per endpoint and per step, and writes ``eval/results/load_<label>.md``
   and ``.json``.

Hard caps, in code and not settable from the command line, so it can never hammer a free service: concurrency at
most 10, at most ``MAX_REQUESTS_PER_STEP`` requests a step, a ``PAUSE_S`` pause between steps, and no new request
after ``LOAD_BUDGET_S`` seconds of load (requests already in flight finish within ``REQUEST_TIMEOUT_S``). A step cut
short by the budget is marked ``truncated``.

Percentiles are nearest-rank: p99 of fewer than 100 requests is the slowest one. An error is any response with
status 400 or above, or a request that failed (timeout, connection error). Latency is measured on the client, so it
includes the network between the client and the server; record the client and its connection with --client-note.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import platform
import random
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

STEPS = (1, 5, 10)
MAX_CONCURRENCY = 10
MAX_REQUESTS_PER_STEP = 100
DEFAULT_REQUESTS_PER_STEP = 40
LOAD_BUDGET_S = 120.0  # wall clock for all steps and pauses together
PAUSE_S = 10.0  # between steps, so the server is idle again before the next step
REQUEST_TIMEOUT_S = 20.0
WAKE_BUDGET_S = 90.0
RESULTS_DIR = Path(__file__).resolve().parent / "results"
USER_AGENT = "smarty-load-test/1"

# Share of requests per endpoint (sums to 1).
MIX = {"log_day": 0.30, "coach": 0.20, "plan": 0.15, "food_search": 0.25, "health": 0.10}
SEARCH_TERMS = ("dal", "roti", "paneer", "rice", "egg", "chicken", "poha", "banana", "idli", "milk")

assert max(STEPS) <= MAX_CONCURRENCY and abs(sum(MIX.values()) - 1.0) < 1e-9


def clamp_requests(n: int) -> int:
    return max(1, min(MAX_REQUESTS_PER_STEP, n))


def schedule(n: int, seed: int) -> list[str]:
    """``n`` endpoint names in exactly the proportions of ``MIX`` (largest remainder), shuffled with ``seed``."""
    exact = {name: share * n for name, share in MIX.items()}
    counts = {name: math.floor(v) for name, v in exact.items()}
    by_remainder = sorted(MIX, key=lambda name: (-(exact[name] - counts[name]), name))
    for name in by_remainder[: n - sum(counts.values())]:
        counts[name] += 1
    plan = [name for name in MIX for _ in range(counts[name])]
    random.Random(seed).shuffle(plan)
    return plan


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile: the smallest value with at least p% of the values at or below it."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(1, math.ceil(p / 100.0 * len(ordered))) - 1]


@dataclass
class Sample:
    step: int
    endpoint: str
    status: int  # 0 when the request failed without a response
    ms: float
    error: str | None


def _request_for(endpoint: str, i: int, today: str) -> tuple[str, dict[str, str | int], bool]:
    """Path, query parameters and whether it needs the sign-in token."""
    if endpoint == "log_day":
        return "/api/log/day", {"date": today}, True
    if endpoint == "coach":
        return "/api/coach", {"today": today}, True
    if endpoint == "plan":
        return "/api/plan", {"day": today}, True
    if endpoint == "food_search":
        return "/api/foods/search", {"q": SEARCH_TERMS[i % len(SEARCH_TERMS)], "limit": 8}, True
    return "/health", {}, False


async def _one(client: httpx.AsyncClient, step: int, endpoint: str, i: int, today: str, token: str) -> Sample:
    path, params, needs_auth = _request_for(endpoint, i, today)
    headers = {"Authorization": f"Bearer {token}"} if needs_auth else {}
    t0 = time.perf_counter()
    try:
        r = await client.get(path, params=params, headers=headers)
        ms = (time.perf_counter() - t0) * 1000.0
        return Sample(step, endpoint, r.status_code, ms, f"HTTP {r.status_code}" if r.status_code >= 400 else None)
    except httpx.HTTPError as e:
        return Sample(step, endpoint, 0, (time.perf_counter() - t0) * 1000.0, type(e).__name__)


async def _run_step(
    client: httpx.AsyncClient, concurrency: int, n: int, deadline: float, today: str, token: str
) -> tuple[list[Sample], float, bool]:
    concurrency = min(concurrency, MAX_CONCURRENCY)
    plan = schedule(n, seed=1000 + concurrency)
    samples: list[Sample] = []
    next_index = 0

    async def worker() -> None:
        nonlocal next_index
        while next_index < len(plan) and time.monotonic() < deadline:
            i = next_index
            next_index += 1
            samples.append(await _one(client, concurrency, plan[i], i, today, token))

    t0 = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(concurrency)))
    return samples, time.perf_counter() - t0, len(samples) < len(plan)


def _summary(samples: list[Sample]) -> dict:
    ok_ms = [s.ms for s in samples if s.error is None]
    errors = sum(1 for s in samples if s.error is not None)
    statuses: dict[str, int] = {}
    for s in samples:
        key = str(s.status) if s.status else (s.error or "failed")
        statuses[key] = statuses.get(key, 0) + 1

    def r(v: float | None) -> float | None:
        return None if v is None else round(v, 1)

    return {
        "n": len(samples),
        "errors": errors,
        "error_rate": round(errors / len(samples), 4) if samples else None,
        # Latency of successful requests only, so fast failures (a 401, a refused connection) can't flatter it.
        "p50_ms": r(percentile(ok_ms, 50)),
        "p95_ms": r(percentile(ok_ms, 95)),
        "p99_ms": r(percentile(ok_ms, 99)),
        "max_ms": r(max(ok_ms) if ok_ms else None),
        "statuses": dict(sorted(statuses.items())),
    }


async def _wake(client: httpx.AsyncClient) -> tuple[dict, float, int]:
    t0 = time.monotonic()
    attempts = 0
    while True:
        attempts += 1
        try:
            r = await client.get("/health")
            if r.status_code == 200 and r.json().get("status") == "ok":
                return r.json(), time.monotonic() - t0, attempts
        except (httpx.HTTPError, ValueError):
            pass
        if time.monotonic() - t0 > WAKE_BUDGET_S:
            raise SystemExit(f"/health did not answer within {WAKE_BUDGET_S:.0f} s; is the target right?")
        await asyncio.sleep(5)


async def _sign_in(client: httpx.AsyncClient, today: str) -> tuple[str, int]:
    r = await client.post("/api/auth/demo", params={"today": today})
    if r.status_code == 429:
        raise SystemExit("Demo sign-in is rate limited (3 a minute per IP). Wait a minute and run again.")
    if r.status_code != 201:
        raise SystemExit(f"Demo sign-in failed with HTTP {r.status_code}")
    token = r.json()["access_token"]
    plan = await client.post(
        "/api/plan",
        params={"day": today, "today": today},
        json={"veg": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    return token, plan.status_code


def _machine_note(note: str | None) -> str:
    auto = f"{platform.system()} {platform.release()} {platform.machine()}, Python {platform.python_version()}, "
    auto += f"{os.cpu_count()} logical CPUs"  # no host or user name
    return f"{note} ({auto})" if note else auto


async def run(target: str, label: str, requests_per_step: int, client_note: str | None) -> dict:
    n = clamp_requests(requests_per_step)
    today = date.today().isoformat()  # the client's local date; the server accepts a day either side of its own
    limits = httpx.Limits(max_connections=MAX_CONCURRENCY, max_keepalive_connections=MAX_CONCURRENCY)
    async with httpx.AsyncClient(
        base_url=target, timeout=REQUEST_TIMEOUT_S, limits=limits, headers={"User-Agent": USER_AGENT}
    ) as client:
        health, wake_s, wake_attempts = await _wake(client)
        token, plan_setup_status = await _sign_in(client, today)
        started = time.monotonic()
        deadline = started + LOAD_BUDGET_S
        steps = []
        samples: list[Sample] = []
        for k, concurrency in enumerate(STEPS):
            if k:
                if time.monotonic() + PAUSE_S >= deadline:
                    break
                await asyncio.sleep(PAUSE_S)
            step_samples, wall_s, truncated = await _run_step(client, concurrency, n, deadline, today, token)
            samples += step_samples
            by_endpoint = {name: _summary([s for s in step_samples if s.endpoint == name]) for name in MIX}
            steps.append(
                {
                    "concurrency": concurrency,
                    "planned": n,
                    "sent": len(step_samples),
                    "truncated": truncated,
                    "wall_s": round(wall_s, 2),
                    "throughput_rps": round(len(step_samples) / wall_s, 2) if wall_s > 0 else None,
                    "all": _summary(step_samples),
                    "endpoints": by_endpoint,
                }
            )
            print(f"concurrency {concurrency}: {len(step_samples)} requests, {steps[-1]['all']}", file=sys.stderr)
        total_s = time.monotonic() - started
    return {
        "label": label,
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "target": target,
        "client": _machine_note(client_note),
        "server_commit": health.get("commit"),
        "server_foods": health.get("foods"),
        "wake_s": round(wake_s, 1),
        "wake_attempts": wake_attempts,
        "plan_setup_status": plan_setup_status,
        "requests_per_step": n,
        "mix": MIX,
        "caps": {
            "max_concurrency": MAX_CONCURRENCY,
            "max_requests_per_step": MAX_REQUESTS_PER_STEP,
            "load_budget_s": LOAD_BUDGET_S,
            "pause_s": PAUSE_S,
            "request_timeout_s": REQUEST_TIMEOUT_S,
        },
        "load_s": round(total_s, 1),
        "steps": steps,
        "samples": [asdict(s) | {"ms": round(s.ms, 1)} for s in samples],
    }


def _fmt(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.0f}"


def to_markdown(res: dict) -> str:
    lines = [
        f"# Load test: {res['label']}",
        "",
        f"* Date (UTC): {res['date_utc']}",
        f"* Target: {res['target']} (commit `{res['server_commit']}`, {res['server_foods']} foods)",
        f"* Client: {res['client']}",
        f"* Wake-up before the test: {res['wake_s']} s over {res['wake_attempts']} attempt(s), not measured",
        f"* Plan made for the plan GET: HTTP {res['plan_setup_status']}",
        f"* {res['requests_per_step']} requests per step; load phase took {res['load_s']} s including "
        f"{PAUSE_S:.0f} s pauses",
        "* Mix: " + ", ".join(f"{name} {share:.0%}" for name, share in res["mix"].items()),
        "",
        "Latency in ms of successful requests, measured on the client (so it includes the network). Percentiles are "
        "nearest-rank; with fewer than 100 requests p99 is the slowest request. Errors are statuses of 400 and above "
        "or failed requests.",
        "",
        "| Concurrency | Endpoint | n | p50 | p95 | p99 | max | Error rate | Statuses |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for step in res["steps"]:
        rows = [("**all**", step["all"])] + list(step["endpoints"].items())
        for name, s in rows:
            if not s["n"]:
                continue
            statuses = ", ".join(f"{k}: {v}" for k, v in s["statuses"].items())
            lines.append(
                f"| {step['concurrency']} | {name} | {s['n']} | {_fmt(s['p50_ms'])} | {_fmt(s['p95_ms'])} | "
                f"{_fmt(s['p99_ms'])} | {_fmt(s['max_ms'])} | {s['error_rate']:.1%} | {statuses} |"
            )
    lines += ["", "| Concurrency | Sent / planned | Wall time (s) | Throughput (req/s) | Cut short by the budget |"]
    lines += ["|---|---|---|---|---|"]
    for step in res["steps"]:
        lines.append(
            f"| {step['concurrency']} | {step['sent']} / {step['planned']} | {step['wall_s']} | "
            f"{step['throughput_rps']} | {'yes' if step['truncated'] else 'no'} |"
        )
    skipped = [c for c in STEPS if c not in {s["concurrency"] for s in res["steps"]}]
    if skipped:
        lines += ["", f"Steps not run (time budget used up): concurrency {', '.join(map(str, skipped))}."]
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--target", required=True, help="API base URL, e.g. https://smarty-api.onrender.com")
    parser.add_argument("--label", required=True, help="names the results files: load_<label>.md and .json")
    parser.add_argument(
        "--requests-per-step",
        type=int,
        default=DEFAULT_REQUESTS_PER_STEP,
        help=f"same for every step; at most {MAX_REQUESTS_PER_STEP}",
    )
    parser.add_argument("--client-note", help="the client machine and connection, e.g. 'laptop on home Wi-Fi, India'")
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR, help="where to write the results")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", args.label):
        parser.error("--label may use only letters, digits, '-' and '_' (it becomes a file name)")
    if not re.fullmatch(r"https?://[^\s/?#]+/?", args.target):
        parser.error("--target must be an http(s) base URL with no path, e.g. https://smarty-api.onrender.com")
    args.target = args.target.rstrip("/")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    res = asyncio.run(run(args.target, args.label, args.requests_per_step, args.client_note))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    md = args.out_dir / f"load_{args.label}.md"
    md.write_text(to_markdown(res), encoding="utf-8", newline="\n")
    (args.out_dir / f"load_{args.label}.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"Wrote {md} and its .json")


if __name__ == "__main__":
    main()
