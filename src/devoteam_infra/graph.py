"""LangGraph wiring for the full pipeline (9 nodes, linear)."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from devoteam_infra.nodes.classify import classify
from devoteam_infra.nodes.detect import detect
from devoteam_infra.nodes.group import group
from devoteam_infra.nodes.ingest import ingest
from devoteam_infra.nodes.reason import reason
from devoteam_infra.nodes.recommend import recommend
from devoteam_infra.nodes.report import report
from devoteam_infra.nodes.stats import stats
from devoteam_infra.nodes.validate import validate
from devoteam_infra.state import PipelineState


def build_graph():
    """Build and compile the full pipeline graph."""
    g = StateGraph(PipelineState)

    g.add_node("ingest",    ingest)
    g.add_node("validate",  validate)
    g.add_node("stats",     stats)
    g.add_node("detect",    detect)
    g.add_node("group",     group)
    g.add_node("classify",  classify)
    g.add_node("reason",    reason)
    g.add_node("recommend", recommend)
    g.add_node("report",    report)

    g.add_edge(START,       "ingest")
    g.add_edge("ingest",    "validate")
    g.add_edge("validate",  "stats")
    g.add_edge("stats",     "detect")
    g.add_edge("detect",    "group")
    g.add_edge("group",     "classify")
    g.add_edge("classify",  "reason")
    g.add_edge("reason",    "recommend")
    g.add_edge("recommend", "report")
    g.add_edge("report",    END)

    return g.compile()
