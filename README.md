# ai-testcase-generator

Turn a user story or requirement into structured, reviewable test cases. Paste a story with
acceptance criteria and the tool produces test cases with preconditions, steps, expected
results, priority, type and the ISTQB technique used, plus a traceability matrix showing
which acceptance criteria are covered. It can use a local model through **Ollama**, any
**OpenAI-compatible** endpoint, or an **offline rule-based engine** that needs no model at all.
If the model is down or keeps returning invalid JSON, it falls back to the rule-based engine
automatically. A tester then reviews and edits the cases in a small web UI and exports them
to Excel, CSV, Markdown, Jira/Xray CSV or Gherkin.

![Web UI](docs/screenshot.png)

> The screenshot shows the web UI with the offline rule-based provider (`docs/screenshot.png`).
> Replace it with your own after running with a real model if you like.

## Features

- **Three interfaces, one core**: REST API (FastAPI), CLI (Typer) and a single-page web UI
  served by FastAPI (plain HTML/CSS/JS, no build step).
- **Pydantic v2 schema** for `TestSuite` / `TestCase`: id, title, preconditions, steps,
  expected result, priority, type (functional, negative, boundary, security, usability),
  technique (equivalence partitioning, boundary value analysis, decision table,
  state transition, error guessing) and requirement reference.
- **LLM providers behind one interface**: Ollama native `/api/chat` with a JSON schema in
  `format`, and OpenAI-compatible `/chat/completions` with JSON mode (base URL and key from env).
- **Structured output you can trust**: the model's reply is validated against the schema;
  on failure the validation errors are sent back for **one repair retry**, then the tool
  **falls back** to the rule-based engine. The reason is shown in the suite's notes.
- **Offline rule-based engine** that applies ISTQB techniques to the acceptance criteria:
  Given/When/Then scenarios, 2-value boundary value analysis (step size taken from the
  field's precision, e.g. 9.99 / 10.00 EGP), equivalence partitions for required fields,
  formats and allowed values, collapsed decision tables, state transitions for
  "after N attempts" rules, time-limit and date boundaries, and an error-guessing catalogue.
- **Near-duplicate removal** (text similarity, but cases with different test data are never merged).
- **Traceability matrix**: which acceptance criteria are covered by which cases, coverage %,
  and cases not linked to any criterion. It is recomputed after every edit.
- **Exports**: CSV, Excel (styled header, frozen row, column widths, list validation for
  Priority and Status, traceability and summary sheets), Markdown, Jira/Xray-style CSV
  (one row per step) and Gherkin `.feature`, plus JSON.
- **History**: suites are saved in SQLite via SQLAlchemy and can be reloaded and re-exported.
- **Docker** image and `docker-compose.yml` with an optional Ollama service.
- **104 tests, 99% line coverage**; LLM calls are mocked with respx, so tests run offline.

## Architecture

```mermaid
flowchart LR
    subgraph Interfaces
        CLI[Typer CLI<br>tcgen generate]
        API[FastAPI REST API]
        UI[Web UI<br>HTML + JS] -->|fetch| API
    end

    CLI --> SVC
    API --> SVC
    API --> DB[(SQLite<br>SQLAlchemy)]
    CLI --> DB

    subgraph Core
        SVC[service.generate_suite] --> PARSE[parsing.py<br>story -> criteria]
        SVC --> GEN{Generator}
        GEN -->|LLM| LLM[llm.py<br>prompt templates<br>validate + 1 repair]
        LLM --> OLL[OllamaClient<br>/api/chat]
        LLM --> OAI[OpenAICompatibleClient<br>/chat/completions]
        GEN -->|offline or fallback| RB[rule_based.py<br>ISTQB techniques]
        RB --> CON[constraints.py<br>ranges, rules]
        SVC --> DEDUP[dedup.py]
        SVC --> MODEL[models.py<br>TestSuite + coverage]
    end

    MODEL --> EXP[exporters/<br>csv, xlsx, md, xray, feature, json]
```

Flow: the story is parsed into acceptance criteria (`AC-1`, `AC-2`, ...). The selected
generator returns draft cases. If an LLM provider raises `ProviderError` (unreachable, HTTP
error) or `InvalidModelOutput` (still invalid after one repair), the service switches to the
rule-based generator. Drafts are de-duplicated, numbered `TC-001...`, and wrapped in a
`TestSuite` whose coverage fields are computed from the cases.

## Tech stack

Python 3.11+, FastAPI, Pydantic v2, Typer, SQLAlchemy 2.0 + SQLite, httpx, openpyxl,
plain HTML/CSS/JavaScript, pytest + pytest-cov + respx, ruff, Docker / docker compose,
GitHub Actions. Optional: Ollama or any OpenAI-compatible LLM server.

## Quick start

### Docker

```bash
# App only: uses the rule-based fallback when no model is reachable
docker compose up --build
# open http://localhost:8000

# App + Ollama
docker compose --profile ollama up --build
docker compose exec ollama ollama pull llama3.1:8b
```

### Local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
tcgen serve            # http://127.0.0.1:8000  (API docs at /docs)
```

**Without a model**: set `TCGEN_PROVIDER=rule-based` (or keep `auto`; it falls back by itself).

**With Ollama**: install Ollama, run `ollama pull llama3.1:8b`, keep `TCGEN_PROVIDER=auto`.

**With an OpenAI-compatible server** (OpenAI, vLLM, LM Studio, ...):

```bash
export OPENAI_BASE_URL=https://api.openai.com/v1
export OPENAI_API_KEY=sk-...
export OPENAI_MODEL=gpt-4o-mini
```

| Variable | Default | Meaning |
|---|---|---|
| `TCGEN_PROVIDER` | `auto` | `auto`, `rule-based`, `ollama`, `openai`. `auto` uses OpenAI-compatible if `OPENAI_BASE_URL` is set, otherwise Ollama |
| `OLLAMA_HOST` / `OLLAMA_MODEL` | `http://localhost:11434` / `llama3.1:8b` | Ollama server and model |
| `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL` | - / - / `gpt-4o-mini` | OpenAI-compatible endpoint |
| `TCGEN_TIMEOUT` | `60` | LLM request timeout in seconds |
| `TCGEN_DATABASE_URL` | `sqlite:///./tcgen.db` | Where saved suites live |

## CLI

```bash
tcgen generate examples/money_transfer.md --format xlsx
tcgen generate examples/login_lockout.md -f xlsx -f md -f feature -o out/ --provider rule-based
tcgen generate story.md -f xray --save      # also store it in the history database
tcgen history                               # list saved suites
tcgen serve --port 8000
```

Output:

```
Wrote out/login_lockout.xlsx
Wrote out/login_lockout.md
Wrote out/login_lockout.feature
24 test cases from rule-based; criteria coverage 100.0%
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/api/options` | Allowed priorities, types, techniques, providers, formats |
| POST | `/api/generate` | `{"story": "...", "provider": "auto"}` -> `TestSuite` |
| POST | `/api/export/{format}` | Export a (possibly edited) suite sent in the body |
| POST | `/api/suites` | Save a suite -> `{"id": 1}` |
| GET | `/api/suites` | History (newest first) |
| GET | `/api/suites/{id}` | Load a saved suite |
| GET | `/api/suites/{id}/export/{format}` | Export a saved suite |
| DELETE | `/api/suites/{id}` | Delete a saved suite |

Formats: `csv`, `xlsx`, `md`, `xray`, `feature`, `json`.

```bash
curl -s -X POST localhost:8000/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"story": "# Transfer\n## Acceptance Criteria\n1. The amount must be between 10 and 50,000 EGP.", "provider": "rule-based"}'
```

```json
{
  "title": "Transfer",
  "cases": [
    {"id": "TC-001", "title": "Amount: just below the minimum (9.99 EGP) is rejected",
     "priority": "High", "type": "boundary", "technique": "boundary_value_analysis",
     "requirement_ref": "AC-1", "...": "..."}
  ],
  "provider": "rule-based",
  "coverage": [{"criterion_id": "AC-1", "case_ids": ["TC-001", "..."], "covered": true}],
  "coverage_percent": 100.0
}
```

Interactive docs: `http://localhost:8000/docs`.

## Examples

`examples/` has three stories: login with account lockout, money transfer with limits, and a
poultry-farm daily feed entry form with quantity rules. Their rule-based outputs in every
format are committed in `examples/output/`. Regenerate them with:

```bash
for f in examples/*.md; do
  tcgen generate "$f" -p rule-based -f md -f csv -f xlsx -f xray -f feature -f json -o examples/output
done
```

## Running tests

```bash
pip install -e ".[dev]"
pytest --cov                 # 104 tests, coverage report in the terminal
ruff check src tests && ruff format --check src tests
```

No real model is called in tests. Ollama and OpenAI-compatible HTTP calls are mocked with
respx; the repair and fallback logic is tested with a fake client.

## Project structure

```
src/tcgen/
  models.py            Pydantic models, enum normalisation, computed coverage
  parsing.py           story text -> title, narrative, acceptance criteria (GWT aware)
  constraints.py       regex extraction of ranges, precision, required, formats, limits...
  service.py           generate_suite(): provider choice, fallback, dedup, IDs
  dedup.py             near-duplicate removal
  db.py                SQLAlchemy repository for saved suites
  api.py               FastAPI app factory
  cli.py               Typer CLI
  generators/
    base.py            Generator protocol, ProviderError, InvalidModelOutput
    rule_based.py      offline ISTQB engine
    llm.py             prompts, JSON extraction, validation, repair retry
    providers.py       OllamaClient, OpenAICompatibleClient
  prompts/             system.md, generate.md, repair.md (string.Template)
  exporters/           csv + xray (tabular.py), excel.py, markdown.py, gherkin.py
  web/static/          index.html, app.js, style.css
tests/                 pytest suite (API, CLI, LLM mocks, rules, exports, DB)
examples/              user stories + generated outputs
docs/INTERVIEW_NOTES.md
```

## Limitations

Generated test cases are a starting point, not a finished test plan. The rule-based engine
only understands the patterns it was written for, and an LLM can misread a requirement or
invent behaviour. A tester should always review, edit and approve the cases; the web UI is
built for that step.

## License

MIT, see [LICENSE](LICENSE).
