"""Stats node — period-wide summary feeding the report and the LLM context.

Two outputs:

1. **summary_statistics** — per numeric metric: min / mean / p95 / max.
   These end up in the report and are also sent (as a compact JSON blob) to
   the LLM so it can reason about magnitudes.
2. **service_availability** — per service: % of slots online, plus how many
   minutes were degraded vs offline (each slot = 30 minutes in this dataset).
"""

from __future__ import annotations

import statistics
from collections import Counter

from devoteam_infra.schemas import (
    AnalysisPeriod,
    MetricRecord,
    MetricStat,
    ServiceAvailability,
)
from devoteam_infra.state import PipelineState

# Slot duration in minutes — derived from the brief's 30-minute cadence.
# If a future dataset uses a different cadence we infer it from the median
# delta between consecutive timestamps instead of hard-coding 30.
DEFAULT_SLOT_MINUTES = 30

NUMERIC_FIELDS: tuple[str, ...] = (
    "cpu_usage",
    "memory_usage",
    "latency_ms",
    "disk_usage",
    "network_in_kbps",
    "network_out_kbps",
    "io_wait",
    "thread_count",
    "active_connections",
    "error_rate",
    "temperature_celsius",
    "power_consumption_watts",
)


def _p95(values: list[float]) -> float:
    """Robust 95th percentile that works on small lists.

    ``statistics.quantiles`` needs n >= 2; we fall back to ``max`` for
    pathological inputs rather than raising.
    """
    if len(values) < 2:
        return max(values) if values else 0.0
    qs = statistics.quantiles(values, n=20)  # n=20 → 5% buckets → index 18 = p95
    return qs[18]


def _infer_slot_minutes(records: list[MetricRecord]) -> int:
    if len(records) < 2:
        return DEFAULT_SLOT_MINUTES
    deltas = [
        (records[i + 1].timestamp - records[i].timestamp).total_seconds() / 60
        for i in range(len(records) - 1)
    ]
    return int(statistics.median(deltas))


def stats(state: PipelineState) -> PipelineState:
    """Compute summary statistics and service availability."""
    records = state.get("valid_records") or []
    if not records:
        raise ValueError("stats: no valid_records to summarise — did validate run?")

    slot_minutes = _infer_slot_minutes(records)

    summary: dict[str, MetricStat] = {}
    for field in NUMERIC_FIELDS:
        values = [float(getattr(r, field)) for r in records]
        summary[field] = MetricStat(
            min=min(values),
            mean=round(statistics.mean(values), 4),
            p95=round(_p95(values), 4),
            max=max(values),
        )

    availability: dict[str, ServiceAvailability] = {}
    for service in ("database", "api_gateway", "cache"):
        states = Counter(getattr(r.service_status, service) for r in records)
        online = states.get("online", 0)
        degraded = states.get("degraded", 0)
        offline = states.get("offline", 0)
        total = len(records)
        availability[service] = ServiceAvailability(
            online_pct=round(100 * online / total, 2),
            degraded_minutes=degraded * slot_minutes,
            offline_minutes=offline * slot_minutes,
        )

    period = AnalysisPeriod(
        start=records[0].timestamp,
        end=records[-1].timestamp,
        records=len(records),
    )

    return {
        "analysis_period": period,
        "summary_statistics": summary,
        "service_availability": availability,
    }
