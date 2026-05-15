"""Classify node — assign a class + severity to every incident.

The classes mirror the three independent failure modes we identified in the
data analysis (see ``analysis.md`` §3):

- ``overload_spike``               — every numeric metric saturated at once
- ``gateway_cache_degradation``    — sustained api_gateway + cache degraded
- ``db_outage``                    — database offline without load context
- ``mixed``                        — anything that doesn't fit the above cleanly

Severity is a separate axis (low / medium / high / critical) computed from
the number and magnitude of triggered rules. We deliberately compute it
deterministically — the LLM never decides severity, it only explains it.
"""

from __future__ import annotations

from devoteam_infra.schemas import Flag, Incident, IncidentClass, Severity
from devoteam_infra.state import PipelineState

# Flag groups used by the classifier
_NUMERIC_FLAGS: set[Flag] = {
    Flag.CPU_HIGH, Flag.MEM_HIGH, Flag.LATENCY_HIGH, Flag.DISK_HIGH,
    Flag.IOWAIT_HIGH, Flag.ERROR_HIGH, Flag.TEMP_HIGH, Flag.POWER_HIGH,
    Flag.CONN_HIGH, Flag.CPU_ZSCORE, Flag.LATENCY_ZSCORE,
}
_DB_FLAGS: set[Flag] = {Flag.DB_OFFLINE, Flag.DB_DEGRADED}
_API_FLAGS: set[Flag] = {Flag.API_OFFLINE, Flag.API_DEGRADED}
_CACHE_FLAGS: set[Flag] = {Flag.CACHE_OFFLINE, Flag.CACHE_DEGRADED}


def _classify_one(incident: Incident) -> tuple[IncidentClass, Severity]:
    flags = set(incident.triggered_rules)
    numeric_count = len(flags & _NUMERIC_FLAGS)
    has_db = bool(flags & _DB_FLAGS)
    has_api = bool(flags & _API_FLAGS)
    has_cache = bool(flags & _CACHE_FLAGS)

    # --- class ---------------------------------------------------------------
    incident_class: IncidentClass
    if numeric_count >= 5:
        # Every numeric flag tripping together is the signature pattern of a
        # single-node saturation cascade (49 such records in rapport.json).
        incident_class = "overload_spike"
    elif has_api and has_cache and numeric_count <= 1:
        # Long degradation with normal CPU/memory — cache eviction storm.
        incident_class = "gateway_cache_degradation"
    elif has_db and numeric_count <= 1 and not has_api and not has_cache:
        # Database flapping with everything else nominal — connectivity / HA.
        incident_class = "db_outage"
    else:
        incident_class = "mixed"

    # --- severity ------------------------------------------------------------
    # Driven by three signals: how many rules fired, did the DB go offline,
    # and how long the incident lasted.
    severity: Severity
    if Flag.DB_OFFLINE in flags and numeric_count >= 3:
        severity = "critical"
    elif numeric_count >= 5:
        severity = "critical"
    elif numeric_count >= 3 or incident.slot_count >= 4:
        severity = "high"
    elif numeric_count >= 1 or has_db or has_api or has_cache:
        severity = "medium"
    else:
        severity = "low"

    return incident_class, severity


def classify(state: PipelineState) -> PipelineState:
    """Set ``incident_class`` and ``severity`` on every incident in state."""
    incidents = state.get("incidents") or []
    enriched: list[Incident] = []
    for inc in incidents:
        cls, sev = _classify_one(inc)
        enriched.append(inc.model_copy(update={"incident_class": cls, "severity": sev}))
    return {"incidents": enriched}
