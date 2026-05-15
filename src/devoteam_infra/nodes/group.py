"""Group node — merge consecutive flagged records into ``Incident`` objects.

Why this exists: a raw list of 142 flagged rows is operationally useless.
A CTO wants ~20 distinct events with a start, an end, and a duration.

Algorithm:

1. Iterate flagged records in chronological order.
2. Open a new incident the first time we see ``flags != []``.
3. Keep extending the current incident while consecutive records are also
   flagged **and** the gap to the previous flagged slot is ≤ 1.5 × slot.
4. Close it as soon as we hit a healthy slot or the timeline jumps.

The probable cause and recommendations are deliberately left empty — they
are filled in by the LLM nodes (``reason``, ``recommend``) further down.
"""

from __future__ import annotations

from datetime import timedelta

from devoteam_infra.schemas import Flag, FlaggedRecord, Incident
from devoteam_infra.state import PipelineState

# Default cadence — same heuristic as stats.py. Hard-coded fallback keeps
# this node import-free of statistics for clarity.
DEFAULT_SLOT_MINUTES = 30


def _evidence(records: list[FlaggedRecord]) -> dict[str, float]:
    """Surface the most useful "worst-case" numeric values for the report."""
    if not records:
        return {}
    metric_records = [fr.record for fr in records]
    return {
        "cpu_usage_max":            max(r.cpu_usage for r in metric_records),
        "memory_usage_max":         max(r.memory_usage for r in metric_records),
        "latency_ms_max":           max(r.latency_ms for r in metric_records),
        "disk_usage_max":           max(r.disk_usage for r in metric_records),
        "io_wait_max":              max(r.io_wait for r in metric_records),
        "error_rate_max":           max(r.error_rate for r in metric_records),
        "temperature_celsius_max":  max(r.temperature_celsius for r in metric_records),
        "power_consumption_watts_max": max(r.power_consumption_watts for r in metric_records),
        "active_connections_max":   max(r.active_connections for r in metric_records),
    }


def _aggregate_flags(records: list[FlaggedRecord]) -> list[Flag]:
    """Union of all flags across the records of a single incident."""
    seen: set[Flag] = set()
    ordered: list[Flag] = []
    for fr in records:
        for f in fr.flags:
            if f not in seen:
                seen.add(f)
                ordered.append(f)
    return ordered


def group(state: PipelineState) -> PipelineState:
    """Stitch consecutive flagged slots into ``Incident`` objects."""
    flagged = state.get("flagged_records") or []
    if not flagged:
        return {"incidents": []}

    slot = timedelta(minutes=DEFAULT_SLOT_MINUTES)
    max_gap = slot * 1.5  # tolerate one missed sample inside a long incident

    incidents: list[Incident] = []
    current: list[FlaggedRecord] = []
    prev_ts = None

    def _close():
        nonlocal current
        if not current:
            return
        start = current[0].record.timestamp
        end = current[-1].record.timestamp
        duration_min = int((end - start).total_seconds() / 60) + DEFAULT_SLOT_MINUTES
        incidents.append(
            Incident(
                id=f"INC-{len(incidents) + 1:03d}",
                # incident_class and severity get filled by ``classify``;
                # use "mixed"/"medium" placeholders so the model validates.
                incident_class="mixed",
                severity="medium",
                start=start,
                end=end,
                duration_minutes=duration_min,
                slot_count=len(current),
                triggered_rules=_aggregate_flags(current),
                evidence=_evidence(current),
            )
        )
        current = []

    for fr in flagged:
        ts = fr.record.timestamp
        if fr.flags:
            if current and prev_ts is not None and ts - prev_ts > max_gap:
                _close()
            current.append(fr)
        else:
            _close()
        prev_ts = ts
    _close()

    return {"incidents": incidents}
