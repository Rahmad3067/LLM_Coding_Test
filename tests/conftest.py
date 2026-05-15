"""Shared pytest fixtures (record builders, LLM disabled by default)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from devoteam_infra.schemas import MetricRecord, ServiceStatus


@pytest.fixture(autouse=True)
def _disable_llm(monkeypatch):
    """Force every test to run with LLM nodes disabled (templated outputs)."""
    monkeypatch.setenv("LLM_TOP_N", "0")


def _ts(offset_minutes: int) -> datetime:
    """Return a timestamp at ``2023-10-01T12:00:00Z + offset_minutes``."""
    return datetime(2023, 10, 1, 12, 0, tzinfo=timezone.utc) + timedelta(minutes=offset_minutes)


def make_record(
    offset_minutes: int = 0,
    *,
    cpu_usage: float = 55,
    memory_usage: float = 65,
    latency_ms: float = 130,
    disk_usage: float = 60,
    error_rate: float = 0.02,
    temperature_celsius: float = 60,
    power_consumption_watts: float = 250,
    io_wait: float = 3,
    active_connections: int = 50,
    network_in_kbps: float = 1200,
    network_out_kbps: float = 1100,
    thread_count: int = 150,
    uptime_seconds: int = 360_000,
    database: str = "online",
    api_gateway: str = "online",
    cache: str = "online",
) -> MetricRecord:
    """Build a synthetic, healthy ``MetricRecord``; override any field per test."""
    return MetricRecord(
        timestamp=_ts(offset_minutes),
        cpu_usage=cpu_usage,
        memory_usage=memory_usage,
        latency_ms=latency_ms,
        disk_usage=disk_usage,
        network_in_kbps=network_in_kbps,
        network_out_kbps=network_out_kbps,
        io_wait=io_wait,
        thread_count=thread_count,
        active_connections=active_connections,
        error_rate=error_rate,
        uptime_seconds=uptime_seconds,
        temperature_celsius=temperature_celsius,
        power_consumption_watts=power_consumption_watts,
        service_status=ServiceStatus(database=database, api_gateway=api_gateway, cache=cache),
    )


@pytest.fixture
def healthy_records():
    """Return 20 perfectly healthy records, 30 minutes apart."""
    return [make_record(offset_minutes=30 * i) for i in range(20)]


@pytest.fixture
def overload_record():
    """Return a single record that trips every numeric threshold simultaneously."""
    return make_record(
        offset_minutes=0,
        cpu_usage=99,
        memory_usage=92,
        latency_ms=380,
        disk_usage=95,
        io_wait=14,
        error_rate=0.12,
        temperature_celsius=85,
        power_consumption_watts=380,
        active_connections=130,
    )


@pytest.fixture
def db_offline_record():
    """Return a record with healthy load but the database offline."""
    return make_record(offset_minutes=0, database="offline")
