"""Markdown prompt loader with optional language switching."""

from __future__ import annotations

import os
from pathlib import Path

_DIR = Path(__file__).parent


def load_prompt(name: str, lang: str | None = None) -> str:
    """Return the contents of the prompt ``name``, optionally in ``lang``.

    Resolution order:
    1. ``{name}.{lang}.md`` if ``lang`` (or the ``LLM_LANG`` env var) is set.
    2. ``{name}.md`` (default, French).
    """
    lang = (lang or os.environ.get("LLM_LANG") or "").strip().lower()
    candidates: list[Path] = []
    if lang and lang != "fr":
        candidates.append(_DIR / f"{name}.{lang}.md")
    candidates.append(_DIR / f"{name}.md")

    for path in candidates:
        if path.exists():
            return path.read_text(encoding="utf-8")

    raise FileNotFoundError(
        f"Prompt not found: tried {[str(p) for p in candidates]}"
    )
