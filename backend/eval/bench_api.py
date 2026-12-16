"""Repeatable in-process API latency benchmark for search, parse, and logging."""

from __future__ import annotations

import json
import os
import statistics
import tempfile
import time
from datetime import date
from pathlib import Path

os.environ.setdefault("DATABASE_URL", f"sqlite:///{Path(tempfile.gettempdir()) / 'smarty_bench.db'}")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

from fastapi.testclient import TestClient

from app.main import app


def _pct(sorted_vals: list[float], p: float) -> float:
    idx = min(len(sorted_vals) - 1, max(0, int(round((p / 100.0) * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx], 2)


def run(n: int = 100) -> dict:
    with TestClient(app) as client:
        demo = client.post("/api/auth/demo").json()
        headers = {"Authorization": f"Bearer {demo['access_token']}"}
        today = date.today().isoformat()

        def bench(fn) -> dict:
            times: list[float] = []
            t_start = time.perf_counter()
            for i in range(n):
                t0 = time.perf_counter()
                r = fn(i)
                assert r.status_code in (200, 201), r.text
                times.append((time.perf_counter() - t0) * 1000.0)
            total_s = time.perf_counter() - t_start
            times.sort()
            return {
                "n": n,
                "rps": round(n / max(1e-6, total_s), 1),
                "mean_ms": round(statistics.mean(times), 2),
                "p50_ms": _pct(times, 50),
                "p95_ms": _pct(times, 95),
            }

        search = bench(lambda _: client.get("/api/foods/search?q=paneer", headers=headers))
        parse = bench(lambda _: client.post("/api/foods/parse", headers=headers, json={"text": "2 roti, 1 katori dal"}))
        log = bench(
            lambda i: client.post(
                "/api/log",
                headers=headers,
                json={
                    "eaten_on": today,
                    "meal": "lunch",
                    "client_id": f"bench-{i:06d}",
                    "items": [{"grams": 150, "custom_name": "Dal", "custom_kcal": 180}],
                },
            )
        )
        return {"search": search, "parse": parse, "log": log}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
