# Interview notes: ai-testcase-generator

These notes explain the project in plain English so you can talk about every part of it with
confidence. File names are given so you can open the code while you revise.

---

## 1. The project in one minute

"I built a tool that turns a user story into test cases. You paste the story with its
acceptance criteria, and you get test cases with steps, expected results, priority, type and
the ISTQB technique used, plus a traceability matrix. It can use a local LLM through Ollama,
any OpenAI-compatible API, or a rule-based engine that works with no model at all. If the
model is down or keeps returning bad JSON, it falls back to the rule-based engine, the same
idea I used in my graduation project FocusShift. A tester reviews and edits the cases in a
small web UI and exports them to Excel, CSV, Markdown, Jira/Xray CSV or Gherkin. It has a
REST API, a CLI, SQLite history, Docker, CI and 104 tests with 99% coverage."

---

## 2. How it works end to end

Example: `tcgen generate examples/money_transfer.md --format xlsx`

1. **Parse the story** (`parsing.py`). The title comes from the first heading. Items under a
   heading like "Acceptance Criteria" become criteria `AC-1`, `AC-2`, ... A one-line
   "Given ..., when ..., then ..." is split into its three parts. Multi-line Gherkin scenarios
   and plain prose (split into sentences) also work.
2. **Pick a generator** (`service.py`, `build_generator`). `rule-based`, `ollama`, `openai`,
   or `auto` (OpenAI-compatible if `OPENAI_BASE_URL` is set, otherwise Ollama).
3. **Generate draft cases.**
   - LLM path (`generators/llm.py`): build the prompt from template files, call the model,
     validate the JSON with Pydantic, repair once if needed.
   - Rule-based path (`generators/rule_based.py`): apply test design techniques to each criterion.
4. **Fallback.** If the LLM path raises `ProviderError` or `InvalidModelOutput`, the service
   catches it, writes a note into the suite ("ollama:llama3.1:8b failed ... used the
   rule-based generator instead") and runs the rule-based generator.
5. **Clean up** (`dedup.py`). Remove near-duplicates, then number the cases `TC-001`, `TC-002`...
6. **Build the suite** (`models.py`). `TestSuite` holds the criteria and cases. Coverage,
   coverage % and unlinked case IDs are **computed fields**, so they are always correct,
   even after a reviewer edits the cases.
7. **Export or save.** `exporters/` turns the suite into a file; `db.py` saves it in SQLite.

The CLI, the API and the web UI all call the same `generate_suite()` function. That is what
"three interfaces sharing one core" means.

---

## 3. How the rule-based engine applies each ISTQB technique

All rules are in `generators/rule_based.py`; the text patterns they look for are in
`constraints.py` (small regex functions, each tested on its own).

| Technique | What triggers it | Cases produced | Example (from `examples/`) |
|---|---|---|---|
| **Equivalence partitioning** | Every Given/When/Then criterion; required fields; formats; "one of A, B or C"; "must be different"; "only one ... per day" | One case per valid partition and per invalid partition | "Product category: allowed value 'Clothing' is accepted"; "Email: invalid email format (missing '@') is rejected"; "Zone: empty value is rejected" |
| **Boundary value analysis** (2-value) | "between X and Y", "X-Y characters", "at least X", "must not exceed Y"; decimal-place rules; date rules; time limits | min-1, min, max, max+1, plus one typical valid value | Transfer amount 9.99 / 10.00 / 50,000.00 / 50,000.01 EGP; Password 7 / 8 / 64 / 65 characters; Entry date today vs. tomorrow; 14 min 59 s vs. 15 min |
| **Decision table** | A Given with two or more conditions joined by "and" | Rule 1: all conditions true. Then one rule per condition where only that one is false (a "collapsed" table: n+1 rules instead of 2^n) | "the source balance is not sufficient" and "the daily limit is exceeded" |
| **State transition** | "After N ... attempts ..." and scenarios that mention states (locked, suspended, expired ...) | N-1 attempts: no transition. N attempts: transition happens | 4 failed logins: not locked. 5th failed login: locked |
| **Error guessing** | Keyword catalogue on the whole story, plus extras for each numeric or text field | Password masking, SQL injection, double submit, expired session, non-numeric input, spaces-only input, 31/02 dates, clear error messages | "Double-clicking the submit button processes the request only once" |

Details worth mentioning:

- **The boundary step depends on precision.** "10 to 50,000 EGP" has whole numbers, but it is
  money, so the step is 0.01 and the boundaries are 9.99 and 50,000.01. If another criterion
  says "Quantity accepts at most 1 decimal place", the engine matches it to the Quantity
  range and uses 0.1 (0.9 / 5,000.1). Picking the wrong step is a classic BVA mistake.
- **Daily totals are not form fields.** For "the total of transfers in one day must not exceed
  100,000 EGP", the step says "arrange that the total reaches 100,000.01 EGP with this
  action" instead of "type 100,000.01 into a field".
- **Negative vs. functional type** comes from the "then" part ("rejected", "error",
  "locked"...), so "login is rejected" is a negative case.
- **Unknown criteria are not ignored.** If no rule matches, the engine still writes one
  generic case for that criterion, so coverage stays complete and the reviewer sees it.

---

## 4. Structured LLM output, validation and fallback

Files: `prompts/*.md`, `generators/llm.py`, `generators/providers.py`, `service.py`.

1. **Prompt templates live in files**, not in Python strings. `generate.md` contains the
   story, the criteria IDs to use in `requirement_ref`, the technique rules, the allowed enum
   values (filled in from the Python enums, so they never drift) and an example JSON object.
   They use `string.Template` (`$story`) because the JSON example is full of `{ }` braces
   that would break `str.format`.
2. **Ask for JSON at the API level too.** Ollama gets the Pydantic JSON schema in its
   `format` field (structured outputs); the OpenAI-compatible client sets
   `response_format: {"type": "json_object"}`.
3. **Validate.** `parse_model_output()` strips code fences or chatter around the JSON, then
   calls `DraftSuite.model_validate_json()`. The schema requires at least one case, at least
   one step, a non-empty expected result and valid enum values.
4. **Be lenient where it is safe.** Before validation, small differences are normalised:
   "BVA" or "Boundary Value Analysis" -> `boundary_value_analysis`, "P1" -> `High`, steps as
   a single string -> list of lines. Wrong values that cannot be mapped still fail.
5. **One repair retry.** If validation fails, the conversation continues with the model's own
   bad answer plus a `repair.md` message listing the exact errors (for example
   `cases.0.priority: Input should be 'High', 'Medium' or 'Low'`). Only one retry, to keep
   time and cost bounded.
6. **Fallback.** Network errors, HTTP errors and unexpected response shapes become
   `ProviderError`; a second invalid answer becomes `InvalidModelOutput`. `generate_suite()`
   catches both and uses the rule-based generator, and the note in the suite says why.

Honest note: there was no Ollama model in the environment where this was built, so the
Ollama and OpenAI paths are verified with mocked HTTP (respx) and a fake client, not with
a real model. The request format follows the Ollama and OpenAI API documentation.

---

## 5. Why each technology

| Choice | Why |
|---|---|
| **FastAPI** | Request/response validation from Pydantic models, automatic OpenAPI docs at `/docs`, easy testing with `TestClient`. |
| **Pydantic v2** | One schema used everywhere: LLM output validation, API bodies, JSON export, database payload. Computed fields keep coverage correct. |
| **Typer** | A CLI from type hints; `CliRunner` makes it testable. |
| **SQLAlchemy 2.0 + SQLite** | No server to run; SQLAlchemy keeps the door open for PostgreSQL by changing one URL. |
| **httpx + respx** | Simple sync HTTP client; respx mocks it at the transport level, so tests check the real request body and headers. |
| **openpyxl** | Full control of Excel formatting and data validation, which testers expect. |
| **Plain HTML/JS** | The UI is small; a React build would add tooling and nothing useful. |
| **Ollama** | Free, local, private: stories may contain confidential requirements. Same choice as FocusShift. |
| **ruff, pytest-cov, GitHub Actions** | Fast lint + format check and coverage on every push. |
| **Docker compose profiles** | `docker compose up` runs without a model; `--profile ollama` adds it. |

---

## 6. The hardest parts

1. **Getting boundary values right** (`generators/rule_based.py`: `_decimals_for`,
   `boundary_cases`; `constraints.py`: `numeric_range`, `precision`). The step size must
   come from the field's precision, which may be written in a different criterion or implied
   by a currency. Using `Decimal` instead of `float` avoids values like 9.990000001.
2. **Repair retry and fallback without hiding failures** (`generators/llm.py`, `service.py`).
   The model's errors are turned into short, readable messages for the repair prompt, and the
   fallback writes a note into the suite, so the user always knows which engine produced the
   cases.
3. **Deduplication that does not delete real tests** (`dedup.py`). "Minimum (10.00 EGP) is
   accepted" and "Maximum (50,000.00 EGP) is accepted" are 95% similar as text but are
   different tests. The rule is: compare text similarity only if the test data (numbers and
   quoted values) is the same.
4. **Parsing free-text stories** (`parsing.py`). Real stories mix numbered lists, wrapped
   lines, one-line Given/When/Then and Gherkin blocks. A detail: "Given A and B" is only split
   into two conditions when both sides are full clauses, so "a user with name and email"
   stays one condition and does not create a fake decision table.

---

## 7. Likely interview questions with short answers

**QA angle**

1. **How do you know the generated tests are good?**
   I don't assume they are. Every case links to an acceptance criterion, the traceability
   matrix shows gaps, and a tester reviews and edits the cases before use. The tool's own
   code is tested with 104 automated tests, including the exact boundary values for the examples.

2. **Explain boundary value analysis with your money example.**
   The amount is valid from 10 to 50,000 EGP with two decimals. 2-value BVA tests each
   boundary and its closest invalid neighbour: 9.99 (rejected), 10.00 (accepted), 50,000.00
   (accepted), 50,000.01 (rejected). 3-value BVA would add 10.01 and 49,999.99.

3. **Why a collapsed decision table instead of all combinations?**
   For a rule like "balance sufficient AND limit not exceeded", if any condition is false
   the action is rejected. Testing "all true" plus "each one false" (n+1 rules) covers every
   condition's effect without testing all 2^n combinations.

4. **How did you apply state transition testing?**
   "After 5 failed attempts the account is locked": 4 attempts must not lock, the 5th must.
   The lock lasts 15 minutes, so I also test just before (14:59) and at 15:00. "Exactly at
   15 minutes" is ambiguous in the story, and that is a question I would take to the product owner.

5. **What are the limits of AI-generated tests?** (See section 8.)

6. **Where does your ISTQB knowledge show up in the code?**
   In the technique enum, in each rule of `rule_based.py`, in the prompt rules, and in
   traceability, which ISTQB treats as part of test analysis and design.

**Backend angle**

7. **What happens if Ollama is down?**
   httpx raises a connection error, `OllamaClient` turns it into `ProviderError`, and
   `generate_suite()` catches it and uses the rule-based engine. The response still has
   test cases, `provider` is `"rule-based"` and a note explains the fallback. When I tried it
   locally with nothing listening on the Ollama port, the whole request took about 50 ms.

8. **How do you make an LLM return valid JSON?**
   Three layers: ask for JSON in the prompt and at the API level (schema or JSON mode),
   validate with Pydantic, and send the validation errors back once for a repair. If that
   fails, fall back.

9. **How did you test code that calls an LLM without calling one?**
   respx mocks the HTTP layer, so I assert on the exact request (model, `stream: false`,
   `format`, Authorization header) and control the response. For repair and fallback I use a
   fake client that returns queued answers, for example "not json" then valid JSON.

10. **Why store the suite as JSON in one column instead of a cases table?**
    Suites are always loaded and saved as a whole and never queried by case. A JSON payload
    plus a few summary columns for the history list is simpler. If I needed reporting across
    suites, I would normalise cases into their own table.

11. **Why `create_app()` instead of a global `app`?**
    It's a factory: tests pass in settings with a temporary database, and importing the
    module has no side effects such as creating a database file. Uvicorn runs it with `--factory`.

12. **How is the web UI protected from XSS when it shows user text?**
    The JavaScript never uses `innerHTML` with data; it sets `textContent` and input values,
    so story text is shown as text, not HTML. Edited suites are validated by Pydantic on the
    server before export or save.

---

## 8. Limitations of AI-generated tests, and why a human reviews them

- **The model can invent behaviour** that is not in the story, or miss an implicit rule
  everyone on the team knows.
- **It does not know the real system**: field names, screens, test data, environments.
- **Expected results can sound right and still be wrong.** An expected result is a test
  oracle, and a wrong oracle is worse than no test.
- **Ambiguity is hidden, not solved.** A good tester asks the product owner "Is it unlocked
  at exactly 15:00?"; a generator just picks an answer.
- **The rule-based engine is narrow**: it understands only the patterns it was written for,
  and its steps for unknown criteria are generic.
- **Coverage of criteria is not coverage of risk.** 100% traceability means every criterion
  has a case, not that the important risks are tested well.

That is why the design treats generation as a draft: every case has a `requirement_ref`, the
traceability matrix shows gaps, notes explain fallbacks, and the UI lets a tester edit,
delete and add cases before exporting.

---

## 9. Things I'd improve next

- Measure quality: a small set of stories with expert-written cases, then compare the LLM and
  rule-based output (coverage of criteria, duplicate rate, reviewer edits needed).
- Push directly to Jira/Xray or TestRail through their APIs instead of CSV import.
- Let a case trace to several criteria (`requirement_refs: list[str]`).
- Run LLM generation as a background job with progress, since a local model can take a minute.
- 3-value BVA as an option, and pairwise combinations for larger decision tables.
- Authentication and per-user history if more than one person uses it.
- An end-to-end UI test (Playwright) in CI. I checked the UI with a headless browser
  script while building it, but that script is not part of the test suite.
- Alembic migrations if the database schema starts to change.
