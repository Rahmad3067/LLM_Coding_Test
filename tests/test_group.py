"""Tests for the incident-grouping node."""

from __future__ import annotations

from devoteam_infra.nodes.detect import detect
from devoteam_infra.nodes.group import group
from tests.conftest import make_record


def _run(records):
    """Run the detect → group sub-pipeline and return the incidents."""
    state = {"valid_records": records}
    state |= detect(state)
    state |= group(state)
    return state["incidents"]


def test_no_flags_no_incidents(healthy_records):
    """Healthy records produce no incidents."""
    assert _run(healthy_records) == []


def test_single_flagged_slot_becomes_one_incident(overload_record, healthy_records):
    """A single flagged record becomes exactly one one-slot incident."""
    incidents = _run(healthy_records + [overload_record])
    assert len(incidents) == 1
    inc = incidents[0]
    assert inc.slot_count == 1
    assert inc.duration_minutes == 30


def test_consecutive_flags_merge(healthy_records):
    """Back-to-back flagged slots merge into a single incident."""
    spikes = [
        make_record(
            offset_minutes=30 * (20 + i),
            cpu_usage=99, memory_usage=92, latency_ms=380, disk_usage=95,
            io_wait=14, error_rate=0.12, temperature_celsius=85,
            power_consumption_watts=380, active_connections=130,
        )
        for i in range(4)
    ]
    incidents = _run(healthy_records + spikes)
    assert len(incidents) == 1
    assert incidents[0].slot_count == 4


def test_gap_between_flags_splits_incidents(healthy_records):
    """A healthy slot between two flagged slots splits them into two incidents."""
    spike_a = make_record(offset_minutes=30 * 20, cpu_usage=99, memory_usage=92, latency_ms=380,
                          disk_usage=95, io_wait=14, error_rate=0.12, temperature_celsius=85,
                          power_consumption_watts=380, active_connections=130)
    calm    = make_record(offset_minutes=30 * 21)
    spike_b = make_record(offset_minutes=30 * 22, cpu_usage=99, memory_usage=92, latency_ms=380,
                          disk_usage=95, io_wait=14, error_rate=0.12, temperature_celsius=85,
                          power_consumption_watts=380, active_connections=130)

    incidents = _run(healthy_records + [spike_a, calm, spike_b])
    assert len(incidents) == 2
    assert incidents[0].id == "INC-001"
    assert incidents[1].id == "INC-002"


def test_incident_evidence_carries_peak_values(healthy_records):
    """``incident.evidence`` carries the per-metric maximum across the window."""
    spikes = [
        make_record(offset_minutes=30 * 20, cpu_usage=88,  memory_usage=82, latency_ms=320,
                    disk_usage=86, io_wait=11, error_rate=0.06, temperature_celsius=76,
                    power_consumption_watts=330, active_connections=105),
        make_record(offset_minutes=30 * 21, cpu_usage=99,  memory_usage=92, latency_ms=380,
                    disk_usage=95, io_wait=14, error_rate=0.12, temperature_celsius=85,
                    power_consumption_watts=380, active_connections=130),
    ]
    inc = _run(healthy_records + spikes)[0]
    assert inc.evidence["cpu_usage_max"] == 99
    assert inc.evidence["latency_ms_max"] == 380
    assert inc.slot_count == 2
