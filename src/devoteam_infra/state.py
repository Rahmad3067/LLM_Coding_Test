"""LangGraph State object shared by all pipeline nodes."""

from __future__ import annotations

from typing import TypedDict

from devoteam_infra.schemas import (
    AnalysisPeriod,
    FlaggedRecord,
    Incident,
    MetricRecord,
    MetricStat,
    Recommendation,
    ServiceAvailability,
)


class PipelineState(TypedDict, total=False):
    """State channels populated by successive nodes of the LangGraph pipeline."""

    source: str
    raw_records: list[dict]

    valid_records: list[MetricRecord]
    invalid_count: int

    analysis_period: AnalysisPeriod
    summary_statistics: dict[str, MetricStat]
    service_availability: dict[str, ServiceAvailability]

    flagged_records: list[FlaggedRecord]

    incidents: list[Incident]
    global_recommendations: list[Recommendation]

    output_path: str
