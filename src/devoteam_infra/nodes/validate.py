"""Validate node — Pydantic-typecheck every raw record.

We never fail the whole run for a single bad row: malformed records are
counted but dropped, the rest move forward. The count is reported back so
the final ``output.json`` can surface it transparently.
"""

from __future__ import annotations

import logging

from pydantic import ValidationError

from devoteam_infra.schemas import MetricRecord
from devoteam_infra.state import PipelineState

log = logging.getLogger(__name__)


def validate(state: PipelineState) -> PipelineState:
    """Drop malformed rows; keep validated ``MetricRecord`` objects."""
    raw = state.get("raw_records") or []
    valid: list[MetricRecord] = []
    invalid = 0

    for idx, row in enumerate(raw):
        try:
            valid.append(MetricRecord.model_validate(row))
        except ValidationError as exc:
            invalid += 1
            log.debug("Record %d rejected: %s", idx, exc.errors()[:1])

    # Sort by timestamp so all downstream nodes can assume monotonic order.
    # The sample data is already ordered, but we never trust upstream ordering.
    valid.sort(key=lambda r: r.timestamp)

    return {"valid_records": valid, "invalid_count": invalid}
