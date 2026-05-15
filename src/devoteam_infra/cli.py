"""Typer CLI — entry point ``devoteam-infra``."""

from __future__ import annotations

import logging
import os
import time
from collections import Counter
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from devoteam_infra.graph import build_graph
from devoteam_infra.state import PipelineState

app = typer.Typer(
    help="Devoteam AI Apps — Infrastructure telemetry analysis pipeline.",
    no_args_is_help=True,
    add_completion=False,
)

console = Console()


def _setup_logging(verbose: bool) -> None:
    """Configure root logging based on the ``--verbose`` flag."""
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(asctime)s  %(name)-30s  %(levelname)-7s  %(message)s",
        datefmt="%H:%M:%S",
    )


def _summary_table(state: PipelineState) -> Table:
    """Render the pipeline-summary Rich table."""
    table = Table(title="Pipeline summary", show_header=True, header_style="bold cyan")
    table.add_column("Stage", style="dim")
    table.add_column("Value", justify="right")

    period = state.get("analysis_period")
    if period:
        table.add_row("Analysis period",
                      f"{period.start.date()} → {period.end.date()}  ({period.records} records)")
    table.add_row("Valid records",   str(len(state.get("valid_records") or [])))
    table.add_row("Invalid records", str(state.get("invalid_count") or 0))
    flagged = [fr for fr in (state.get("flagged_records") or []) if fr.flags]
    table.add_row("Flagged records", f"{len(flagged)}")

    incidents = state.get("incidents") or []
    cls = Counter(i.incident_class for i in incidents)
    sev = Counter(i.severity for i in incidents)
    table.add_row("Incidents", str(len(incidents)))
    table.add_row("  by class",    ", ".join(f"{k}={v}" for k, v in cls.most_common()))
    table.add_row("  by severity", ", ".join(f"{k}={v}" for k, v in sev.most_common()))
    table.add_row("Output", str(state.get("output_path") or "(not written)"))
    return table


def _top_incidents_table(state: PipelineState, top: int = 5) -> Table:
    """Render a Rich table of the worst ``top`` incidents."""
    table = Table(title=f"Top {top} incidents (worst first)",
                  show_header=True, header_style="bold yellow")
    table.add_column("ID")
    table.add_column("Severity")
    table.add_column("Class")
    table.add_column("Window")
    table.add_column("Min", justify="right")
    table.add_column("Probable cause", overflow="fold")

    rank = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    incidents = sorted(
        state.get("incidents") or [],
        key=lambda i: (rank[i.severity], i.duration_minutes),
        reverse=True,
    )[:top]
    for inc in incidents:
        table.add_row(
            inc.id,
            inc.severity,
            inc.incident_class,
            f"{inc.start.strftime('%m-%d %H:%M')} → {inc.end.strftime('%H:%M')}",
            str(inc.duration_minutes),
            (inc.probable_cause or "")[:120],
        )
    return table


@app.command()
def run(
    input: Path = typer.Option(
        Path("rapport.json"),
        "--input", "-i",
        help="Path or URI of the telemetry source (file:// or stream:// also accepted).",
    ),
    output: Path = typer.Option(
        Path("output.json"),
        "--output", "-o",
        help="Where to write the final JSON report.",
    ),
    provider: Optional[str] = typer.Option(
        None,
        "--provider",
        help="LLM provider (ollama|mistral|openai|anthropic). Overrides LLM_PROVIDER env var.",
    ),
    model: Optional[str] = typer.Option(
        None,
        "--model",
        help="LLM model name. Overrides LLM_MODEL env var.",
    ),
    top_n: int = typer.Option(
        10,
        "--top-n",
        min=0,
        help="Number of incidents to deep-analyse with the LLM. 0 disables LLM nodes "
             "(templates only).",
    ),
    lang: Optional[str] = typer.Option(
        None,
        "--lang",
        help="Prompt language for the LLM (fr|en). Overrides LLM_LANG env var. Default: fr.",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run the full pipeline on a telemetry file and write ``output.json``."""
    _setup_logging(verbose)
    if provider:
        os.environ["LLM_PROVIDER"] = provider
    if model:
        os.environ["LLM_MODEL"] = model
    if lang:
        os.environ["LLM_LANG"] = lang
    os.environ["LLM_TOP_N"] = str(top_n)

    source = str(input)
    if not source.startswith(("file://", "stream://")):
        source = f"file://{Path(source).expanduser().resolve()}"

    initial: PipelineState = {
        "source": source,
        "output_path": str(output.expanduser().resolve()),
    }

    console.print(f"[bold]→ Running pipeline[/]  provider=[cyan]{os.environ.get('LLM_PROVIDER', 'ollama')}[/]  "
                  f"model=[cyan]{os.environ.get('LLM_MODEL', '(default)')}[/]  top_n=[cyan]{top_n}[/]")
    t0 = time.time()
    graph = build_graph()
    final_state = graph.invoke(initial)
    elapsed = time.time() - t0
    console.print(f"[bold green]✓ Done in {elapsed:.1f}s[/]")

    console.print(_summary_table(final_state))
    console.print(_top_incidents_table(final_state))


@app.command()
def info() -> None:
    """Print resolved configuration (LLM provider, model, etc.)."""
    keys = ["LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "LLM_TEMPERATURE", "LLM_TOP_N", "LLM_LANG"]
    table = Table(title="Resolved environment", show_header=True)
    table.add_column("Variable")
    table.add_column("Value")
    for k in keys:
        table.add_row(k, os.environ.get(k, "(unset → default)"))
    console.print(table)


if __name__ == "__main__":
    app()
