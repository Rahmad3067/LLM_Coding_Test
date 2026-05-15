"""Tests for the anomaly-detection node (thresholds, z-score, service flags)."""

from __future__ import annotations

from devoteam_infra.nodes.detect import detect
from devoteam_infra.schemas import Flag


def test_healthy_records_raise_no_flags(healthy_records):
    """A perfectly healthy series must produce zero flags."""
    state = {"valid_records": healthy_records}
    out = detect(state)
    flagged = [fr for fr in out["flagged_records"] if fr.flags]
    assert flagged == []


def test_overload_trips_every_numeric_rule(overload_record, healthy_records):
    """A full-overload record must trip every numeric threshold rule."""
    state = {"valid_records": healthy_records + [overload_record]}
    out = detect(state)
    last = out["flagged_records"][-1]
    flags = set(last.flags)

    must_include = {
        Flag.CPU_HIGH, Flag.MEM_HIGH, Flag.LATENCY_HIGH, Flag.DISK_HIGH,
        Flag.IOWAIT_HIGH, Flag.ERROR_HIGH, Flag.TEMP_HIGH, Flag.POWER_HIGH,
        Flag.CONN_HIGH,
    }
    assert must_include.issubset(flags), f"missing rules: {must_include - flags}"


def test_zscore_catches_spike_below_threshold():
    """A CPU spike under the static threshold but >3σ above baseline must still fire."""
    from tests.conftest import make_record

    baseline = [make_record(offset_minutes=30 * i, cpu_usage=50) for i in range(30)]
    spike = make_record(offset_minutes=30 * 30, cpu_usage=84)
    state = {"valid_records": baseline + [spike]}
    flags = set(detect(state)["flagged_records"][-1].flags)
    assert Flag.CPU_HIGH not in flags
    assert Flag.CPU_ZSCORE in flags


def test_service_offline_raises_dedicated_flag(db_offline_record, healthy_records):
    """A DB-offline record must raise ``DB_OFFLINE`` without spurious numeric flags."""
    state = {"valid_records": healthy_records + [db_offline_record]}
    out = detect(state)
    flags = set(out["flagged_records"][-1].flags)
    assert Flag.DB_OFFLINE in flags
    assert Flag.CPU_HIGH not in flags
    assert Flag.LATENCY_HIGH not in flags
