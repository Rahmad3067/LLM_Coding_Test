"""Tests for the Pydantic input / output contracts."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devoteam_infra.schemas import (
    InfraReport,
    MetricRecord,
    ServiceStatus,
)


def test_metric_record_round_trip(overload_record):
    """A valid record serialises and re-validates without drift."""
    payload = overload_record.model_dump(mode="json")
    again = MetricRecord.model_validate(payload)
    assert again == overload_record


def test_metric_record_rejects_unknown_keys():
    """``extra='forbid'`` must reject schema drift on the input record."""
    bad = {
        **_minimal_payload(),
        "unknown_field": "boom",
    }
    with pytest.raises(ValidationError):
        MetricRecord.model_validate(bad)


def test_metric_record_clamps_percentages():
    """Percentage fields must reject values above 100."""
    with pytest.raises(ValidationError):
        MetricRecord.model_validate({
            **_minimal_payload(),
            "cpu_usage": 110,
        })


def test_service_status_rejects_unknown_state():
    """Service-status values must be one of online / degraded / offline."""
    with pytest.raises(ValidationError):
        ServiceStatus.model_validate({
            "database": "burning",
            "api_gateway": "online",
            "cache": "online",
        })


def test_infra_report_can_be_constructed_empty():
    """An empty (but otherwise valid) report must round-trip through JSON."""
    from devoteam_infra.schemas import AnalysisPeriod

    r = InfraReport(
        analysis_period=AnalysisPeriod(
            start="2023-10-01T00:00:00Z",
            end="2023-10-01T01:00:00Z",
            records=0,
        ),
        summary_statistics={},
        service_availability={},
        incidents=[],
        global_recommendations=[],
    )
    again = InfraReport.model_validate_json(r.model_dump_json())
    assert again.analysis_period.records == 0


def _minimal_payload():
    """Return the minimal valid payload for a ``MetricRecord``."""
    return {
        "timestamp": "2023-10-01T12:00:00Z",
        "cpu_usage": 50,
        "memory_usage": 50,
        "latency_ms": 100,
        "disk_usage": 50,
        "network_in_kbps": 1000,
        "network_out_kbps": 1000,
        "io_wait": 1,
        "thread_count": 100,
        "active_connections": 50,
        "error_rate": 0.01,
        "uptime_seconds": 1000,
        "temperature_celsius": 50,
        "power_consumption_watts": 200,
        "service_status": {"database": "online", "api_gateway": "online", "cache": "online"},
    }
