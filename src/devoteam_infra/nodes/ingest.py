"""Ingest node — load raw records from a source URI.

Supports two source schemes (the brief explicitly mentions both options:
*"fichier JSON ou flux en temps réel"*):

- ``file://<path>``     — read a JSON array from disk (batch mode, the default).
- ``stream://<path>``   — same payload but exposed via an async generator
                          downstream; for now we still materialise the list so
                          the rest of the graph stays synchronous. The streaming
                          flavour is a thin wrapper around the file reader and
                          is wired up in the CLI layer (Step 4).

We keep ingestion deliberately dumb: no validation, no typing, just JSON →
``list[dict]``. The next node (``validate``) is where Pydantic takes over.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

from devoteam_infra.state import PipelineState


def _path_from_uri(source: str) -> Path:
    parsed = urlparse(source)
    if parsed.scheme not in {"file", "stream", ""}:
        raise ValueError(f"Unsupported source scheme: {parsed.scheme!r} (got {source!r})")
    # urlparse splits "file:///abs/path" into netloc="" path="/abs/path",
    # and "file://./relative" into netloc="." path="/relative" — we want
    # the user-perceived path either way.
    raw = parsed.path if parsed.scheme else source
    if parsed.netloc and parsed.netloc not in {"", "localhost"}:
        raw = f"{parsed.netloc}{parsed.path}"
    return Path(raw).expanduser().resolve()


def ingest(state: PipelineState) -> PipelineState:
    """Read every record from the configured source into ``state['raw_records']``."""
    source = state.get("source")
    if not source:
        raise ValueError("PipelineState.source is required (e.g. 'file:///abs/path/rapport.json')")

    path = _path_from_uri(source)
    if not path.exists():
        raise FileNotFoundError(f"Source file not found: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError(
            f"Expected a JSON array of telemetry records at {path}, got {type(payload).__name__}"
        )

    return {"raw_records": payload}
