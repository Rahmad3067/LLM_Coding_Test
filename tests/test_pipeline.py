"""End-to-end pipeline test on the real ``rapport.json`` (LLM disabled)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devoteam_infra.graph import build_graph

RAPPORT = Path(__file__).resolve().parents[1] / "rapport.json"


@pytest.mark.skipif(not RAPPORT.exists(), reason="rapport.json not bundled")
def test_full_pipeline_produces_validated_output_json(tmp_path):
    """Run the full graph end-to-end and assert the deliverable is well-formed."""
    output = tmp_path / "output.json"
    initial = {
        "source": f"file://{RAPPORT}",
        "output_path": str(output),
    }
    final = build_graph().invoke(initial)

    assert final["analysis_period"].records == 500
    assert len(final["incidents"]) > 50
    assert len(final["incidents"]) < 200
    assert len(final["global_recommendations"]) >= 1

    assert output.exists()
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert set(payload) >= {
        "analysis_period",
        "summary_statistics",
        "service_availability",
        "incidents",
        "global_recommendations",
    }

    av = payload["service_availability"]
    assert av["database"]["online_pct"]    == pytest.approx(88.2, abs=0.05)
    assert av["api_gateway"]["online_pct"] == pytest.approx(86.6, abs=0.05)
    assert av["cache"]["online_pct"]       == pytest.approx(93.2, abs=0.05)
