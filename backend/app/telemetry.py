"""Lightweight in-process request latency and ML inference telemetry."""

from __future__ import annotations

import json
import logging
import threading
from collections import defaultdict, deque

logger = logging.getLogger("smarty.telemetry")

_MAX_SAMPLES = 500


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((p / 100.0) * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx], 2)


class TelemetryStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._req_latencies: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=_MAX_SAMPLES))
        self._req_counts: dict[str, int] = defaultdict(int)
        self._inf_latencies: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=_MAX_SAMPLES))
        self._inf_counts: dict[str, int] = defaultdict(int)
        self._inf_versions: dict[str, str] = {}

    def record_request(self, method: str, path: str, status: int, latency_ms: float) -> None:
        key = f"{method} {path}"
        with self._lock:
            self._req_counts[key] += 1
            self._req_latencies[key].append(latency_ms)
        logger.debug(json.dumps({"event": "http", "route": key, "status": status, "latency_ms": round(latency_ms, 2)}))

    def record_inference(self, component: str, model_version: str, latency_ms: float) -> None:
        with self._lock:
            self._inf_counts[component] += 1
            self._inf_latencies[component].append(latency_ms)
            self._inf_versions[component] = model_version
        logger.debug(
            json.dumps(
                {
                    "event": "inference",
                    "component": component,
                    "model_version": model_version,
                    "latency_ms": round(latency_ms, 2),
                }
            )
        )

    def snapshot(self) -> dict:
        with self._lock:
            reqs = {}
            for route, vals in self._req_latencies.items():
                s = sorted(vals)
                reqs[route] = {
                    "count": self._req_counts[route],
                    "p50_ms": _percentile(s, 50),
                    "p95_ms": _percentile(s, 95),
                }
            models = {}
            for comp, vals in self._inf_latencies.items():
                s = sorted(vals)
                models[comp] = {
                    "version": self._inf_versions.get(comp, "unknown"),
                    "count": self._inf_counts[comp],
                    "p50_ms": _percentile(s, 50),
                    "p95_ms": _percentile(s, 95),
                }
        return {"requests": reqs, "models": models}


telemetry = TelemetryStore()
