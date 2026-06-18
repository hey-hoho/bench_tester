from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from typing import Iterable

from src.models import RequestRecord


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]

    values = sorted(values)
    rank = (len(values) - 1) * p / 100.0
    low = int(rank)
    high = min(low + 1, len(values) - 1)
    weight = rank - low
    return values[low] * (1 - weight) + values[high] * weight


def summarize(records: Iterable[RequestRecord], elapsed_seconds: float) -> dict:
    rows = list(records)
    total = len(rows)
    success = sum(1 for r in rows if r.ok)

    latencies = [r.latency_ms for r in rows]
    ttft_values = [r.ttft_ms for r in rows if r.ttft_ms is not None]
    tps_values = [r.tps for r in rows if r.tps is not None]

    error_counter = Counter(r.error_type or "none" for r in rows if not r.ok)
    status_counter = Counter(str(r.status_code) for r in rows if r.status_code is not None)

    return {
        "total_requests": total,
        "success_requests": success,
        "failed_requests": total - success,
        "success_rate": (success / total) if total else 0.0,
        "elapsed_seconds": elapsed_seconds,
        "rps": (total / elapsed_seconds) if elapsed_seconds > 0 else 0.0,
        "latency_ms": {
            "p50": _percentile(latencies, 50),
            "p90": _percentile(latencies, 90),
            "p95": _percentile(latencies, 95),
            "p99": _percentile(latencies, 99),
            "avg": (sum(latencies) / len(latencies)) if latencies else 0.0,
            "min": min(latencies) if latencies else 0.0,
            "max": max(latencies) if latencies else 0.0,
        },
        "ttft_ms": {
            "p50": _percentile(ttft_values, 50),
            "p90": _percentile(ttft_values, 90),
            "p95": _percentile(ttft_values, 95),
            "p99": _percentile(ttft_values, 99),
            "avg": (sum(ttft_values) / len(ttft_values)) if ttft_values else 0.0,
            "samples": len(ttft_values),
        },
        "tps": {
            "avg": (sum(tps_values) / len(tps_values)) if tps_values else 0.0,
            "samples": len(tps_values),
        },
        "error_distribution": dict(error_counter),
        "status_distribution": dict(status_counter),
        "records": [asdict(r) for r in rows],
    }
