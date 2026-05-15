"""Reason node — LLM-generated probable cause per incident.

Engineering trade-off baked into this node:

- We do **not** call the LLM for all ~100 incidents. With a 7B local model
  that would take 20+ minutes and most of the per-incident text would be
  redundant (49 overload_spike incidents share the same root cause).
- Instead we call the LLM **only for the N most severe incidents**
  (default: 10). The rest get a deterministic templated cause based on
  their ``incident_class``.

This keeps the demo fast, reproducible, *and* still showcases real LLM
reasoning on the incidents that actually matter to the CTO.

Configurable via ``LLM_TOP_N`` env var (set to 0 to skip the LLM entirely).
"""

from __future__ import annotations

import logging
import os
from typing import Iterable

from devoteam_infra.llm import get_chat_model
from devoteam_infra.prompts import load_prompt
from devoteam_infra.schemas import CauseExplanation, Incident
from devoteam_infra.state import PipelineState

log = logging.getLogger(__name__)

# Deterministic fallback used for incidents we don't send to the LLM.
_TEMPLATE_CAUSES: dict[str, str] = {
    "overload_spike": (
        "Saturation simultanée de plusieurs ressources (CPU, mémoire, latence, "
        "disque, température), signature d'un nœud applicatif sous-dimensionné "
        "face à un pic de charge ; cascade de retries amplifiant la pression CPU."
    ),
    "gateway_cache_degradation": (
        "Passerelle API et cache dégradés simultanément avec une charge CPU "
        "nominale : probable tempête d'éviction du cache provoquant des miss "
        "en cascade que la passerelle ne peut pas absorber."
    ),
    "db_outage": (
        "Base de données offline alors que la charge applicative reste nominale : "
        "probable problème de connectivité, d'épuisement du pool de connexions, "
        "ou d'absence de bascule HA automatique."
    ),
    "mixed": (
        "Combinaison de symptômes qui ne rentre pas dans un patron unique ; "
        "voir les règles déclenchées pour le détail."
    ),
}

_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def _rank_for_llm(incidents: list[Incident]) -> list[Incident]:
    """Sort by (severity desc, duration desc) — these are the ones worth LLM time."""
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


def _llm_cause(model, prompt_template: str, inc: Incident) -> str | None:
    """Call the LLM with structured output; return the cause string on success."""
    structured = model.with_structured_output(CauseExplanation)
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
    )
    try:
        result: CauseExplanation = structured.invoke(rendered)
        return (result.probable_cause or "").strip() or None
    except Exception as exc:  # noqa: BLE001 — LLM failures must never crash the run
        log.warning("LLM cause failed for %s: %s", inc.id, exc)
        return None


def reason(state: PipelineState) -> PipelineState:
    """Fill ``incident.probable_cause`` for every incident."""
    incidents = state.get("incidents") or []
    if not incidents:
        return {"incidents": []}

    top_n = int(os.environ.get("LLM_TOP_N", "10"))
    use_llm = top_n > 0
    prompt_template = load_prompt("reason") if use_llm else None
    model = get_chat_model() if use_llm else None

    ranked = _rank_for_llm(incidents)
    llm_ids: set[str] = {i.id for i in ranked[:top_n]} if use_llm else set()

    enriched: list[Incident] = []
    for inc in incidents:
        cause: str | None = None
        if use_llm and inc.id in llm_ids:
            cause = _llm_cause(model, prompt_template, inc)
        if not cause:
            cause = _TEMPLATE_CAUSES.get(inc.incident_class, _TEMPLATE_CAUSES["mixed"])
        enriched.append(inc.model_copy(update={"probable_cause": cause}))

    log.info(
        "reason: %d incidents (LLM-analysed top %d), provider=%s",
        len(enriched), len(llm_ids), os.environ.get("LLM_PROVIDER", "ollama"),
    )
    return {"incidents": enriched}
