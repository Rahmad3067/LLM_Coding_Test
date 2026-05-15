"""Report node — assemble & write the final ``output.json``.

This is the only node with a real side effect (file write). Everything that
comes before is in-memory transformations, which makes the pipeline easy
to test and reuse from a library context.

We:

1. Build an ``InfraReport`` Pydantic model from the accumulated state.
   This **revalidates the whole document** before it touches disk — a final
   safety net catches any schema drift introduced by earlier nodes.
2. Sort incidents from worst to least bad (by severity, then duration).
3. Serialise with ``model_dump_json(indent=2)``.
4. Write the file and put the path back into state.
"""

from __future__ import annotations

import logging
from pathlib import Path

from devoteam_infra.schemas import Incident, InfraReport
from devoteam_infra.state import PipelineState

log = logging.getLogger(__name__)

_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def _sort_incidents(incidents: list[Incident]) -> list[Incident]:
    return sorted(
        incidents,
        key=lambda i: (_SEVERITY_RANK[i.severity], i.duration_minutes, i.start),
        reverse=True,
    )


def report(state: PipelineState) -> PipelineState:
    """Write ``output.json`` and return its path."""
    output_path = state.get("output_path", "output.json")

    period = state.get("analysis_period")
    if period is None:
        raise ValueError("report: analysis_period missing — did stats run?")

    document = InfraReport(
        analysis_period=period,
        summary_statistics=state.get("summary_statistics") or {},
        service_availability=state.get("service_availability") or {},
        incidents=_sort_incidents(state.get("incidents") or []),
        global_recommendations=state.get("global_recommendations") or [],
    )

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(document.model_dump_json(indent=2), encoding="utf-8")

    log.info("report: wrote %d incidents to %s", len(document.incidents), path)
    return {"output_path": str(path)}
