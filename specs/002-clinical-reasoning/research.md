# Research: Clinical Reasoning Pipeline

## R1: Where the turn pipeline lives
- **Decision**: Add a new module, `src/clinical/pipeline.py`, with `answer_turn(question, context, *, include_sources, limit) -> TurnResult`. `routes._answer_turn` becomes a thin call to it, and the benchmark runner calls the same function in-process.
- **Rationale**: one implementation of a turn (constitution V). The benchmark then measures exactly what users get.
- **Alternatives**: benchmark over HTTP (needs a running server, slower, harder to test). Keep the logic in routes (the benchmark would duplicate it).

## R2: Intake as one JSON call
- **Decision**: `src/clinical/intake.py`. A single `ollama.chat(..., response_format="json", think=False)` call returns the Case Record (facts, red flags, missing, decision, register, questions, query_type). The questions to ask come from the same call, so an ask turn costs exactly one model call.
- **Rationale**: ask turns stay fast (SC-006: under 20 s). JSON mode on qwen3 is reliable with thinking off. `parse_json_content` already exists.
- **Failure**: invalid JSON or schema → `None`, and the pipeline falls back to the legacy single-step answer (FR-016). `OllamaUnavailableError` still propagates to the existing 503 handler.

## R3: Counting consecutive question turns
- **Decision**: count the assistant messages at the end of `context.history` that were question turns. A question turn is identified by its text: it ends with `?`, and it carries no plan or diagnosis headings. The intake prompt gets this count. The pipeline then enforces the cap in code: if the count is 2 or more, `decision` is forced to `answer`.
- **Rationale**: no DB migration (spec assumption). Enforcing in code makes SC-005 hold even when the model ignores the instruction.
- **Alternatives**: a `kind` column on messages (needs a migration and an API change). Trusting the model alone (not testable).

## R4: Differential, then multi-query retrieval
- **Decision**: `src/clinical/differential.py`. One JSON call (thinking on, `REASONING_MODEL`) returns 3–6 entries `{name, kind: common|rare|cant_miss, supporting, conflicting}`, with at least 1 `cant_miss` when relevant. Then `retrieve_for_case` in `src/rag/retriever.py` runs these queries:
  - the case summary (limit 4)
  - each of the top 4 differential names (limit 2 each)
  - `"<name> treatment management"` for the top 2 (limit 3 each)

  It merges the per-query results round-robin by rank, dedupes by `(source, page, text)` (the first occurrence wins), and caps at `CASE_PASSAGE_LIMIT` (12). Scores from different queries are not comparable, and round-robin keeps every diagnosis and management query represented under the cap. It reuses `retrieve_guidelines` and therefore `search_chunks`, so the embeddings, the shared client and `QUERY_LOCK` all come for free.
- **Rationale**: rare chapters are reached by name, not by symptom similarity. Management queries supply plan content.
- **Cost**: about 8 embedding plus search calls, roughly 100 ms each locally. That is negligible next to generation.

## R5: Answer generation and register
- **Decision**: `generate_case_answer(...)` in `src/rag/generator.py` with focused prompts:
  - **Shared base:** style and safety.
  - **Clinician register:** ranked differential with reasoning, then the full fixed-section plan.
  - **Patient register:** likely causes in plain language, what to do now, when to seek care, and a short plan using the same sections, simplified.
  - **Urgent decision:** both registers get an "Urgent:" opening line first.

  The plan sections are fixed constants (`PLAN_SECTIONS`). Any section that is not covered must say: "Not covered by the available references — confirm with a clinician or pharmacist."
- **Rationale**: FR-008, FR-008a, FR-012 and FR-013. The fixed constants let the benchmark check sections deterministically.
- The existing `generate_grounded_answer` stays as the fallback path and is still used by `/api/ask`.

## R6: Per-step models and thinking
- **Decision**: `ollama.chat` gains keyword arguments `model: str | None` and `think: bool | None`. These are passed through as Ollama's `model` and `think` fields; `think` is omitted when it is None. New settings, each defaulting to `GENERATION_MODEL`: `INTAKE_MODEL`, `REASONING_MODEL`, `ANSWER_MODEL` and `JUDGE_MODEL`.
- **Rationale**: FR-014. Model comparisons need only an env change.

## R7: Benchmark design
- **Decision**:
  - **Case file:** `evaluation/cases/clinical-v1.json`, schema_version 2, 30 cases: 12 common, 10 rare/can't-miss, 8 incomplete. Each case has opening patient message(s), a scripted `follow_up` reply used when the assistant asks, an `expected_diagnosis` with synonyms, `ask_first`, `red_flags` (with match terms), `required_plan_elements` (with match terms) and a `register`. Cases are drafted from StatPearls chapters that are in the index.
  - **Runner:** `scripts/run_clinical_benchmark.py --pipeline baseline|clinical`. `baseline` runs today's single-step logic, so the baseline stays reproducible after the change.
  - **Scoring:** `src/evaluation/clinical_benchmark.py`. Deterministic checks:
    - asked-first: the first reply is a question turn (same detector as R3)
    - top-3 diagnosis: expected or synonym in the first 3 diagnosis names mentioned
    - plan completeness: element matched, or the section is explicitly marked "not covered"
    - red flags missed: an expected flag with no term match and no urgent advice

    An LLM judge (`JUDGE_MODEL`, JSON) counts unsupported claims against the passages used.
  - **Reports:** Markdown plus JSON in `evaluation/reports/`. Aggregate tables are copied into `specs/002-clinical-reasoning/benchmark.md` (constitution VII).
- **Rationale**: deterministic where possible, so runs are comparable. The existing `matching_terms` is reused. The v1 `load_cases` stays for the old script.

## R8: Hardware fit
- **Decision**: the defaults stay `qwen3:8b` for every step. This fits in 8 GB VRAM, and Ollama keeps one model loaded, so no swaps. Documented candidates for experiments: qwen3:4b for intake, qwen3:14b (partial offload) for reasoning, medgemma:4b. A different model per step triggers a model swap on each step, a latency cost noted in the quickstart.
