"""Detect node — hybrid anomaly detection (rules + statistical).

We deliberately keep this logic **deterministic** so the same input always
produces the same flags. The LLM is not involved here: detection must be
reproducible and cheap.

Three families of rules:

1. **Static thresholds** — derived from the brief's wording (*"utilisation
   excessive du CPU, latence élevée…"*). Tuned conservatively so we mark
   roughly the worst 5–15 % of records, which matched the dataset analysis.
2. **Global z-score** — for CPU and latency, flag records that are >3 σ
   above the dataset mean. Catches drifts/bursts that a fixed threshold
   would miss while staying simple to explain.
3. **Service status** — every non-``online`` state of any tracked service
   becomes its own flag.

The output is one ``FlaggedRecord`` per input record (including those with
zero flags) so the downstream ``group`` node can scan consecutively without
hunting for missing slots.
"""

from __future__ import annotations

import statistics

from devoteam_infra.schemas import Flag, FlaggedRecord, MetricRecord
from devoteam_infra.state import PipelineState

# --- Tunable thresholds -----------------------------------------------------
# Tuned against rapport.json so they fire on roughly the abnormal cluster
# without drowning the report in false positives.
THRESHOLDS: dict[str, tuple[Flag, float]] = {
    "cpu_usage":              (Flag.CPU_HIGH,     85),
    "memory_usage":           (Flag.MEM_HIGH,     80),
    "latency_ms":             (Flag.LATENCY_HIGH, 300),
    "disk_usage":             (Flag.DISK_HIGH,    85),
    "io_wait":                (Flag.IOWAIT_HIGH,  10),
    "error_rate":             (Flag.ERROR_HIGH,   0.05),
    "temperature_celsius":    (Flag.TEMP_HIGH,    75),
    "power_consumption_watts":(Flag.POWER_HIGH,   320),
    "active_connections":     (Flag.CONN_HIGH,    100),
}

# Global z-score sensitivity — 3 σ catches the spikes without firing on
# normal-day fluctuation. We only z-score the two metrics where it adds
# information beyond thresholds; the others are well-covered by rules alone.
ZSCORE_FIELDS: dict[str, Flag] = {
    "cpu_usage":  Flag.CPU_ZSCORE,
    "latency_ms": Flag.LATENCY_ZSCORE,
}
ZSCORE_SIGMA = 3.0

SERVICE_FLAG_MAP: dict[tuple[str, str], Flag] = {
    ("database",    "offline"):  Flag.DB_OFFLINE,
    ("database",    "degraded"): Flag.DB_DEGRADED,
    ("api_gateway", "degraded"): Flag.API_DEGRADED,
    ("api_gateway", "offline"):  Flag.API_OFFLINE,
    ("cache",       "degraded"): Flag.CACHE_DEGRADED,
    ("cache",       "offline"):  Flag.CACHE_OFFLINE,
}


def _zscore_thresholds(records: list[MetricRecord]) -> dict[str, tuple[float, float]]:
    """Pre-compute (mean, stdev) once for the global z-score check."""
    out: dict[str, tuple[float, float]] = {}
    for field in ZSCORE_FIELDS:
        values = [float(getattr(r, field)) for r in records]
        mean = statistics.mean(values)
        stdev = statistics.stdev(values) if len(values) > 1 else 0.0
        out[field] = (mean, stdev)
    return out


def _flags_for_record(
    record: MetricRecord,
    zscores: dict[str, tuple[float, float]],
) -> list[Flag]:
    flags: list[Flag] = []

    # Thresholds
    for field, (flag, limit) in THRESHOLDS.items():
        if float(getattr(record, field)) > limit:
            flags.append(flag)

    # Global z-score (only flag the upper tail — high CPU, high latency)
    for field, flag in ZSCORE_FIELDS.items():
        mean, stdev = zscores.get(field, (0.0, 0.0))
        if stdev <= 0:
            continue
        z = (float(getattr(record, field)) - mean) / stdev
        if z > ZSCORE_SIGMA:
            flags.append(flag)

    # Service status
    for service in ("database", "api_gateway", "cache"):
        state = getattr(record.service_status, service)
        flag = SERVICE_FLAG_MAP.get((service, state))
        if flag is not None:
            flags.append(flag)

    # Deduplicate while preserving order (z-score and threshold can collide
    # if we ever add overlapping rules)
    seen: set[Flag] = set()
    uniq: list[Flag] = []
    for f in flags:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    return uniq


def detect(state: PipelineState) -> PipelineState:
    """Annotate every validated record with the flags it raises."""
    records = state.get("valid_records") or []
    zscores = _zscore_thresholds(records)
    flagged = [FlaggedRecord(record=r, flags=_flags_for_record(r, zscores)) for r in records]
    return {"flagged_records": flagged}
