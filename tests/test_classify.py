"""Tests for the classify node (incident class + severity)."""

from __future__ import annotations

from devoteam_infra.nodes.classify import classify
from devoteam_infra.nodes.detect import detect
from devoteam_infra.nodes.group import group
from tests.conftest import make_record


def _run(records):
    """Run the detect → group → classify sub-pipeline and return the incidents."""
    state = {"valid_records": records}
    state |= detect(state)
    state |= group(state)
    state |= classify(state)
    return state["incidents"]


def test_overload_pattern_is_critical_overload_spike(healthy_records):
    """A full-overload record is classified as critical / overload_spike."""
    spike = make_record(offset_minutes=30 * 20,
                        cpu_usage=99, memory_usage=92, latency_ms=380, disk_usage=95,
                        io_wait=14, error_rate=0.12, temperature_celsius=85,
                        power_consumption_watts=380, active_connections=130)
    inc = _run(healthy_records + [spike])[0]
    assert inc.incident_class == "overload_spike"
    assert inc.severity == "critical"


def test_isolated_db_outage_is_db_outage_medium(healthy_records):
    """A standalone DB outage is classified as medium / db_outage."""
    db_only = make_record(offset_minutes=30 * 20, database="offline")
    inc = _run(healthy_records + [db_only])[0]
    assert inc.incident_class == "db_outage"
    assert inc.severity == "medium"


def test_gateway_cache_pair_is_gateway_cache_degradation(healthy_records):
    """Concurrent api_gateway + cache degradation is classified as gateway_cache_degradation."""
    soft = make_record(
        offset_minutes=30 * 20,
        api_gateway="degraded",
        cache="degraded",
    )
    inc = _run(healthy_records + [soft])[0]
    assert inc.incident_class == "gateway_cache_degradation"
    assert inc.severity == "medium"


def test_critical_when_db_offline_compounds_with_numeric(healthy_records):
    """DB offline together with ≥3 numeric flags is escalated to critical."""
    nasty = make_record(
        offset_minutes=30 * 20,
        cpu_usage=99, memory_usage=92, latency_ms=380,
        database="offline",
    )
    inc = _run(healthy_records + [nasty])[0]
    assert inc.severity == "critical"
