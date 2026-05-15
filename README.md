# Devoteam AI Apps — Infrastructure Telemetry Pipeline

Modular AI pipeline that ingests infrastructure telemetry, deterministically
detects anomalies, groups them into incidents, and uses an LLM to produce a
structured `output.json` report with prioritised, French-language
recommendations for the CTO.

> **Technical test:** Devoteam AI Apps — Problem #1 (*"Optimisation de
> l'infrastructure technique pour Jean, CTO"*).
> The application is structured as a **LangGraph** of nine successive
> nodes: `ingest → validate → stats → detect → group → classify → reason →
> recommend → report` — matching the brief's wording *"étapes (ou nœuds)
> qui se succèdent pour transformer et enrichir les données"*.

---

## What it does

1. Reads 500 infrastructure telemetry records from `rapport.json`
   (CPU, memory, latency, network, temperature, power, service status, …).
2. Computes summary statistics and service availability over the period.
3. Detects abnormal records using a **hybrid** of static thresholds and
   global z-score; flags non-online service states.
4. Merges consecutive flagged records into incidents (107 distinct events).
5. Classifies each incident into one of four classes
   (`overload_spike`, `gateway_cache_degradation`, `db_outage`, `mixed`)
   with a severity level (`low` / `medium` / `high` / `critical`).
6. Calls an LLM (Ollama / Mistral / OpenAI / Anthropic — configurable)
   on the **top-N worst incidents** to produce a probable cause and
   prioritised recommendations; the rest get deterministic templates.
7. Writes the final `output.json` (Pydantic-validated) to disk.

---

## Quick start

```bash
# 1. Install
uv sync                                    # or: pip install -e .

# 2. Run Ollama locally (default LLM provider)
ollama serve &
ollama pull mistral:7b-instruct

# 3. Run the pipeline
uv run devoteam-infra run \
  --input rapport.json \
  --output output.json \
  --top-n 10
```

End-to-end runtime is about **2–3 minutes** with `--top-n 10` on a CPU-only
machine, or **< 1 second** with `--top-n 0` (template-only mode, no LLM).

---

## CLI

```bash
uv run devoteam-infra --help

# Defaults: --input rapport.json --output output.json --top-n 10
uv run devoteam-infra run

# Use a paid provider instead of local Ollama
LLM_PROVIDER=mistral uv run devoteam-infra run --top-n 20
LLM_PROVIDER=openai  uv run devoteam-infra run --model gpt-4o-mini

# Offline / reproducible: no LLM at all
uv run devoteam-infra run --top-n 0

# Inspect resolved configuration
uv run devoteam-infra info
```

### Environment variables

| Variable          | Default                  | Purpose                                          |
|-------------------|--------------------------|--------------------------------------------------|
| `LLM_PROVIDER`    | `ollama`                 | `ollama` / `mistral` / `openai` / `anthropic`    |
| `LLM_MODEL`       | (provider-dependent)     | Model name override                              |
| `LLM_BASE_URL`    | `http://localhost:11434` | Ollama endpoint                                  |
| `LLM_TEMPERATURE` | `0.1`                    | Sampling temperature for the LLM                 |
| `LLM_TOP_N`       | `10`                     | Incidents to deep-analyse with the LLM. `0` disables LLM nodes entirely. |
| `LLM_GLOBAL_TOP`  | `10`                     | Incidents shown as context in the global prompt  |
| `LLM_LANG`        | `fr`                     | Prompt language (`fr` default, `en` available). Override with `--lang`. |

---

## Pipeline diagram

```text
            ┌─────────┐
            │ ingest  │  file:// or stream:// adapter → raw JSON dicts
            └────┬────┘
                 ▼
            ┌─────────┐
            │validate │  Pydantic — drop / flag malformed rows
            └────┬────┘
                 ▼
            ┌─────────┐
            │  stats  │  per-metric mean/p95/max + service availability %
            └────┬────┘
                 ▼
            ┌─────────┐
            │ detect  │  static thresholds + global z-score + service rules
            └────┬────┘
                 ▼
            ┌─────────┐
            │  group  │  merge consecutive flags into Incident objects
            └────┬────┘
                 ▼
            ┌─────────┐
            │classify │  incident_class + severity (deterministic rules)
            └────┬────┘
                 ▼
            ┌─────────┐
            │ reason  │  LLM call (top-N) → probable_cause; templates for the rest
            └────┬────┘
                 ▼
            ┌─────────┐
            │recommend│  LLM call (top-N + global) → prioritised actions
            └────┬────┘
                 ▼
            ┌─────────┐
            │ report  │  validate + write output.json
            └─────────┘
```

See **`ARCHITECTURE.md`** for the node-by-node design rationale.

---

## Project layout

```text
src/devoteam_infra/
├── schemas.py              # All Pydantic data contracts (input, intermediate, output)
├── state.py                # LangGraph State (TypedDict)
├── graph.py                # Graph wiring — 9 nodes, linear
├── cli.py                  # Typer CLI (`run`, `info`)
├── llm.py                  # LLM provider abstraction (ollama / mistral / openai / anthropic)
├── nodes/
│   ├── ingest.py           # file:// & stream:// source adapter
│   ├── validate.py         # Pydantic validation, drop malformed
│   ├── stats.py            # mean / p95 / max + service availability
│   ├── detect.py           # thresholds + z-score + service flags
│   ├── group.py            # consecutive flags → Incident objects
│   ├── classify.py         # class + severity (deterministic)
│   ├── reason.py           # LLM probable cause (top-N + templates)
│   ├── recommend.py        # LLM recs per incident + global synthesis
│   └── report.py           # validate & write output.json
└── prompts/
    ├── reason.md           # French prompt for cause analysis
    ├── recommend.md        # French prompt for per-incident recs
    └── global_recommend.md # French prompt for period-wide synthesis

tests/                      # pytest — schemas, detect, group, classify, end-to-end
analysis.md                 # Pre-build data analysis & design rationale
problem2-hypotheses.md      # Contingency plan for the (missing) second problem
output.json                 # Generated — the deliverable
rapport.json                # Input — 500 telemetry records over ~10 days
```

---

## Design choices in one minute

| Decision                                       | Why                                                                                         |
|------------------------------------------------|---------------------------------------------------------------------------------------------|
| **LangGraph** for orchestration                | The brief explicitly says *"étapes (ou nœuds) qui se succèdent"* — graph wording fits.    |
| **Pydantic v2** for every state object         | Free JSON schema, validates the output before write, integrates with `with_structured_output`. |
| **Deterministic detection, LLM for reasoning** | The patterns in the data are reproducible — using an LLM to detect them would add cost, latency, and hallucination risk for zero gain. The LLM earns its keep at the *reasoning* and *recommendation* stages. |
| **`LLM_TOP_N` gate**                           | A 7B local model can't reasonably analyse 107 incidents in a demo. Top-N + class templates keeps cost bounded **and** still showcases LLM quality on the incidents that matter. |
| **Template fallback for every LLM call**       | Pipeline still produces a usable `output.json` if Ollama is down, the model fails, or the JSON output is malformed. Zero LLM-downtime risk. |
| **Provider abstraction via env var**           | Reviewer can swap `LLM_PROVIDER=mistral` (or OpenAI / Anthropic) and re-run with no code change. |
| **Markdown prompts in `prompts/`**             | Iterate on prompts without touching Python.                                                 |
| **French output**                              | The SME and the brief are in French — recommendations land directly in the CTO's hands.   |

---

## Tests

```bash
uv run pytest                              # 19 tests, < 1 second, no LLM dependency
```

The autouse fixture in `tests/conftest.py` forces `LLM_TOP_N=0` everywhere,
so the suite never hits Ollama. The end-to-end test (`test_pipeline.py`)
asserts the **exact** service-availability numbers (88.2 / 86.6 / 93.2 %)
that match the data analysis.

---

## Further reading

- **`analysis.md`** — the full pre-build data analysis: what the dataset
  contains, the three failure modes hidden in it, and why each
  recommendation is justified.
- **`problem2-hypotheses.md`** — ranked guesses for the second problem
  (not in the PDF) plus the modular-skeleton strategy.
- **`ARCHITECTURE.md`** — node-by-node design rationale.
