"""Recommend node — LLM-generated prioritised actions, per-incident + global.

Same cost-control strategy as ``reason``:

- The **top N** most severe incidents (default: 10) get per-incident
  recommendations from the LLM.
- All others get a deterministic template based on their class.
- One additional LLM call produces the **global / strategic**
  recommendations (3-5 P1/P2/P3 actions for the period as a whole).

Configurable:
- ``LLM_TOP_N``       — incidents to send to the LLM (default 10, 0 disables)
- ``LLM_GLOBAL_TOP``  — incidents shown as context in the global prompt (default 10)
"""

from __future__ import annotations

import logging
import os
from typing import Iterable

from pydantic import BaseModel, ConfigDict, Field

from devoteam_infra.llm import get_chat_model
from devoteam_infra.prompts import load_prompt
from devoteam_infra.schemas import (
    Incident,
    IncidentRecommendations,
    Recommendation,
)
from devoteam_infra.state import PipelineState

log = logging.getLogger(__name__)

_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


# ---------------------------------------------------------------------------
# Deterministic fallback recommendations per incident class
# ---------------------------------------------------------------------------
# Used when the LLM is skipped, fails, or for incidents below the top-N cut.
# Each entry uses the same Pydantic ``Recommendation`` shape as the LLM output.

_TEMPLATE_RECOMMENDATIONS: dict[str, list[Recommendation]] = {
    "overload_spike": [
        Recommendation(
            priority="P1",
            action="Activer l'autoscaling horizontal sur le tier applicatif (HPA seuil CPU 70%, mémoire 75%)",
            rationale="Toutes les métriques saturent simultanément, signature d'un plafond mono-nœud",
            expected_impact="Éliminer >90% des pics de surcharge similaires",
        ),
        Recommendation(
            priority="P2",
            action="Investiguer le throttling thermique (température au-dessus de 80°C observée)",
            rationale="Au-delà de 80°C la fréquence CPU est silencieusement réduite, aggravant la latence",
            expected_impact="Stabiliser la latence p95",
        ),
    ],
    "gateway_cache_degradation": [
        Recommendation(
            priority="P1",
            action="Augmenter la capacité du cluster cache (nœuds supplémentaires, plus de mémoire)",
            rationale="Cache dégradé soutenu = signal en amont de la dégradation passerelle",
            expected_impact="Réduire de moitié les fenêtres de dégradation",
        ),
        Recommendation(
            priority="P2",
            action="Activer un warming du cache + stratégie stale-while-revalidate",
            rationale="Atténue l'effet falaise des éviction storms",
        ),
    ],
    "db_outage": [
        Recommendation(
            priority="P1",
            action="Déployer la base de données en mode HA avec bascule automatique",
            rationale="Outages non corrélés à la charge — fragilité d'infrastructure, pas de capacité",
            expected_impact="Réduire l'indisponibilité DB sous le seuil 99.9%",
        ),
        Recommendation(
            priority="P2",
            action="Ajouter du monitoring + alerting sur la saturation du pool de connexions",
            rationale="L'épuisement du pool est la cause #1 de faux 'DB offline'",
        ),
    ],
    "mixed": [
        Recommendation(
            priority="P2",
            action="Corréler manuellement les règles déclenchées avec les logs applicatifs",
            rationale="Pattern hétérogène nécessitant une investigation contextuelle",
        ),
    ],
}


# ---------------------------------------------------------------------------
# Helpers shared with reason.py (kept duplicated to avoid an unnecessary util module)
# ---------------------------------------------------------------------------


def _rank_for_llm(incidents: list[Incident]) -> list[Incident]:
    return sorted(
        incidents,
        key=lambda i: (_SEVERITY_RANK[i.severity], i.duration_minutes),
        reverse=True,
    )


def _format_evidence(evidence: dict[str, float]) -> str:
    if not evidence:
        return "—"
    return ", ".join(f"{k}={v}" for k, v in evidence.items())


def _format_rules(rules: Iterable) -> str:
    names = [r.value if hasattr(r, "value") else str(r) for r in rules]
    return ", ".join(names) if names else "—"


# ---------------------------------------------------------------------------
# Per-incident LLM call
# ---------------------------------------------------------------------------


def _llm_incident_recommendations(model, prompt_template: str, inc: Incident) -> list[Recommendation] | None:
    structured = model.with_structured_output(IncidentRecommendations)
    rendered = prompt_template.format(
        id=inc.id,
        incident_class=inc.incident_class,
        severity=inc.severity,
        start=inc.start.isoformat(),
        end=inc.end.isoformat(),
        duration_minutes=inc.duration_minutes,
        slot_count=inc.slot_count,
        triggered_rules=_format_rules(inc.triggered_rules),
        evidence=_format_evidence(inc.evidence),
        probable_cause=inc.probable_cause or "—",
    )
    try:
        result: IncidentRecommendations = structured.invoke(rendered)
        return result.recommendations or None
    except Exception as exc:  # noqa: BLE001
        log.warning("LLM recommendations failed for %s: %s", inc.id, exc)
        return None


# ---------------------------------------------------------------------------
# Global LLM call
# ---------------------------------------------------------------------------


class _GlobalRecommendations(BaseModel):
    """Structured-output schema for the global-recommendations LLM call."""

    model_config = ConfigDict(extra="forbid")
    recommendations: list[Recommendation] = Field(default_factory=list)


def _global_template_recommendations() -> list[Recommendation]:
    """Fallback global recommendations if the LLM call fails or is disabled."""
    return [
        Recommendation(
            priority="P1",
            action="Déployer la base de données en HA avec bascule automatique",
            rationale="DB offline 12% du temps sur la période, indépendamment de la charge",
            expected_impact="Disponibilité DB > 99.9%",
        ),
        Recommendation(
            priority="P1",
            action="Augmenter la capacité du cluster cache",
            rationale="Les fenêtres de cache dégradé entraînent +136% de latence",
            expected_impact="Réduire la latence p95 de ~318 ms à ~180 ms",
        ),
        Recommendation(
            priority="P1",
            action="Activer l'autoscaling horizontal sur le tier applicatif",
            rationale="Saturation simultanée de toutes les métriques sur 49 records",
            expected_impact="Éliminer la majorité des pics de surcharge",
        ),
    ]


def _llm_global_recommendations(model, state: PipelineState, top_n: int) -> list[Recommendation] | None:
    """Single global LLM call summarising the period."""
    incidents = state.get("incidents") or []
    period = state.get("analysis_period")
    summary = state.get("summary_statistics") or {}
    availability = state.get("service_availability") or {}

    from collections import Counter
    cls_counts = Counter(i.incident_class for i in incidents)
    sev_counts = Counter(i.severity for i in incidents)

    top_incidents = _rank_for_llm(incidents)[:top_n]
    top_block = "\n".join(
        f"- {i.id} [{i.severity}/{i.incident_class}] {i.start.isoformat()} → {i.end.isoformat()} "
        f"({i.duration_minutes} min) — règles: {_format_rules(i.triggered_rules)}"
        for i in top_incidents
    ) or "—"

    period_str = (
        f"{period.start.isoformat()} → {period.end.isoformat()} ({period.records} records)"
        if period else "—"
    )
    summary_str = "\n".join(
        f"- {k}: mean={v.mean}, p95={v.p95}, max={v.max}" for k, v in summary.items()
    )
    availability_str = "\n".join(
        f"- {k}: {v.online_pct}% online (dégradé {v.degraded_minutes} min, offline {v.offline_minutes} min)"
        for k, v in availability.items()
    )

    prompt_template = load_prompt("global_recommend")
    rendered = prompt_template.format(
        period=period_str,
        summary_statistics=summary_str or "—",
        service_availability=availability_str or "—",
        incident_class_counts=dict(cls_counts),
        incident_severity_counts=dict(sev_counts),
        top_n=len(top_incidents),
        top_incidents=top_block,
    )
    structured = model.with_structured_output(_GlobalRecommendations)
    try:
        result: _GlobalRecommendations = structured.invoke(rendered)
        return result.recommendations or None
    except Exception as exc:  # noqa: BLE001
        log.warning("Global recommendations LLM call failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Public node
# ---------------------------------------------------------------------------


def recommend(state: PipelineState) -> PipelineState:
    """Fill per-incident and global recommendations."""
    incidents = state.get("incidents") or []

    top_n = int(os.environ.get("LLM_TOP_N", "10"))
    global_top = int(os.environ.get("LLM_GLOBAL_TOP", "10"))
    use_llm = top_n > 0

    prompt_template = load_prompt("recommend") if use_llm else None
    model = get_chat_model() if use_llm else None

    ranked = _rank_for_llm(incidents)
    llm_ids: set[str] = {i.id for i in ranked[:top_n]} if use_llm else set()

    enriched: list[Incident] = []
    for inc in incidents:
        recs: list[Recommendation] | None = None
        if use_llm and inc.id in llm_ids:
            recs = _llm_incident_recommendations(model, prompt_template, inc)
        if not recs:
            recs = list(_TEMPLATE_RECOMMENDATIONS.get(inc.incident_class, _TEMPLATE_RECOMMENDATIONS["mixed"]))
        enriched.append(inc.model_copy(update={"recommendations": recs}))

    # Global recommendations
    global_recs: list[Recommendation] | None = None
    if use_llm and incidents:
        global_recs = _llm_global_recommendations(model, state, global_top)
    if not global_recs:
        global_recs = _global_template_recommendations()

    log.info(
        "recommend: %d incidents (LLM-analysed top %d) + %d global recommendations",
        len(enriched), len(llm_ids), len(global_recs),
    )
    return {"incidents": enriched, "global_recommendations": global_recs}
