"""Pydantic data contracts for the pipeline (input records, incidents, final report)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, NonNegativeInt


ServiceState = Literal["online", "degraded", "offline"]


class ServiceStatus(BaseModel):
    """Status of the three backend services co-monitored with the host."""

    model_config = ConfigDict(extra="forbid")

    database: ServiceState
    api_gateway: ServiceState
    cache: ServiceState


class MetricRecord(BaseModel):
    """One telemetry sample as found in ``rapport.json``."""

    model_config = ConfigDict(extra="forbid")

    timestamp: datetime
    cpu_usage: float = Field(ge=0, le=100)
    memory_usage: float = Field(ge=0, le=100)
    latency_ms: NonNegativeFloat
    disk_usage: float = Field(ge=0, le=100)
    network_in_kbps: NonNegativeFloat
    network_out_kbps: NonNegativeFloat
    io_wait: NonNegativeFloat
    thread_count: NonNegativeInt
    active_connections: NonNegativeInt
    error_rate: float = Field(ge=0, le=1)
    uptime_seconds: NonNegativeInt
    temperature_celsius: float
    power_consumption_watts: NonNegativeFloat
    service_status: ServiceStatus


class Flag(str, Enum):
    """Atomic anomaly flags raised by the detection node."""

    CPU_HIGH = "cpu_high"
    MEM_HIGH = "mem_high"
    LATENCY_HIGH = "latency_high"
    DISK_HIGH = "disk_high"
    IOWAIT_HIGH = "iowait_high"
    ERROR_HIGH = "error_high"
    TEMP_HIGH = "temp_high"
    POWER_HIGH = "power_high"
    CONN_HIGH = "conn_high"
    CPU_ZSCORE = "cpu_zscore"
    LATENCY_ZSCORE = "latency_zscore"
    DB_OFFLINE = "db_offline"
    DB_DEGRADED = "db_degraded"
    API_DEGRADED = "api_degraded"
    API_OFFLINE = "api_offline"
    CACHE_DEGRADED = "cache_degraded"
    CACHE_OFFLINE = "cache_offline"


Severity = Literal["low", "medium", "high", "critical"]
IncidentClass = Literal["overload_spike", "gateway_cache_degradation", "db_outage", "mixed"]


class FlaggedRecord(BaseModel):
    """A ``MetricRecord`` annotated with the rules it tripped."""

    model_config = ConfigDict(extra="forbid")

    record: MetricRecord
    flags: list[Flag]


class Incident(BaseModel):
    """A merged run of consecutive flagged records."""

    model_config = ConfigDict(extra="forbid")

    id: str
    incident_class: IncidentClass
    severity: Severity
    start: datetime
    end: datetime
    duration_minutes: int
    slot_count: int
    triggered_rules: list[Flag]
    evidence: dict[str, float]
    probable_cause: str | None = None
    recommendations: list["Recommendation"] = Field(default_factory=list)


class Recommendation(BaseModel):
    """One actionable item produced by the recommend node."""

    model_config = ConfigDict(extra="forbid")

    priority: Literal["P1", "P2", "P3"]
    action: str
    rationale: str
    expected_impact: str | None = None


class CauseExplanation(BaseModel):
    """Structured output of the reason LLM node."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str
    probable_cause: str


class IncidentRecommendations(BaseModel):
    """Structured output of the per-incident recommend LLM call."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str
    recommendations: list[Recommendation]


class MetricStat(BaseModel):
    """Min / mean / p95 / max for a single numeric metric over the period."""

    model_config = ConfigDict(extra="forbid")
    mean: float
    p95: float
    max: float
    min: float


class ServiceAvailability(BaseModel):
    """Availability summary for a single service over the period."""

    model_config = ConfigDict(extra="forbid")
    online_pct: float
    degraded_minutes: int = 0
    offline_minutes: int = 0


class AnalysisPeriod(BaseModel):
    """Time window covered by the analysis."""

    model_config = ConfigDict(extra="forbid")
    start: datetime
    end: datetime
    records: int


class InfraReport(BaseModel):
    """Full JSON document written to ``output.json``."""

    model_config = ConfigDict(extra="forbid")

    analysis_period: AnalysisPeriod
    summary_statistics: dict[str, MetricStat]
    service_availability: dict[str, ServiceAvailability]
    incidents: list[Incident]
    global_recommendations: list[Recommendation]
