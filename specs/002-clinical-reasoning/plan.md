# Implementation Plan: Clinical Reasoning Pipeline

**Branch**: `002-clinical-reasoning` | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-clinical-reasoning/spec.md`

## Summary

Replace the single "retrieve 5 chunks → answer" step with a per-turn pipeline:

1. **Intake** (one JSON call): case record and an ask / answer / urgent decision. Ask turns return 1–3 questions immediately.
2. **Differential** (one JSON call, thinking on): ranked diagnoses, including rare and can't-miss ones.
3. **Multi-query retrieval** for the case, each diagnosis, and management. Results are deduped and capped at 12 passages.
4. **Register-adapted answer** with a fixed-section management plan that flags gaps.

A fixed 30-case benchmark measures the baseline first, then every change. Each step's model is a setting. Any step failure falls back to today's single-step answer.

## Technical Context

**Language/Version**: Python 3.11 (tabs)

**Primary Dependencies**: FastAPI, Pydantic v2, qdrant-client (local), Ollama HTTP via `urllib`. No new dependencies.

**Storage**: unchanged (SQLite chat history, local Qdrant). The benchmark uses JSON and Markdown files in `evaluation/`.

**Testing**: pytest with `ollama.chat` and retrieval monkeypatched. No live model is needed (constitution VI).

**Target Platform**: Windows 11 laptop, RTX 3070 (8 GB), 16 GB RAM

**Project Type**: local web service (FastAPI and a static UI) plus CLI scripts

**Performance Goals**: question turn under 20 s; answer turn under 60 s (SC-006)

**Constraints**: local only; existing API shapes unchanged; `src/rag/teb` untouched

**Scale/Scope**: single user; 30 benchmark cases; about 8 new or changed modules

## Constitution Check

| Principle | Status |
|---|---|
| I. Source-grounded safety | PASS. Questions and urgent advice make no claims. Plan gaps are flagged. The answer prompt keeps the rule that nothing appears without excerpt support. |
| II. Local-first | PASS. Only Ollama is used. |
| III. Validate at boundary | PASS. Schemas are unchanged. New failures map to the existing 503, or to a fallback (not a 500). |
| IV. Resource lifecycle | PASS. Multi-query retrieval reuses the shared client via `retrieve_guidelines`. There is no new per-request resource. |
| V. Single source of truth | PASS. One `answer_turn`, used by routes and the benchmark. Plan sections and the question-turn detector are defined once. Results use dataclasses. |
| VI. Test-backed | PASS. Unit tests cover parsing, enforced rules, the cap, dedupe, fallback, and the API compatibility of question turns. |
| VII. Measured quality | PASS. The baseline runs before the pipeline is wired. Reports go in `benchmark.md`, and the SC-004 safety gate is enforced. |

The design phase raised no violations. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/002-clinical-reasoning/
├── plan.md  research.md  data-model.md  quickstart.md
├── contracts/api.md  contracts/benchmark-cli.md
├── benchmark.md          # baseline and after tables (written during implement)
└── tasks.md              # /speckit-tasks
```

### Source Code

```text
config/settings.py                 # + INTAKE/REASONING/ANSWER/JUDGE_MODEL, MAX_CONSECUTIVE_QUESTIONS, CASE_PASSAGE_LIMIT
src/llm/ollama.py                  # chat(): + model=, think=
src/clinical/__init__.py           # new
src/clinical/intake.py             # new: CaseRecord, assess_turn(), is_question_turn(), count_trailing_question_turns()
src/clinical/differential.py       # new: DifferentialEntry, build_differential()
src/clinical/pipeline.py           # new: TurnResult, answer_turn() (incl. legacy fallback)
src/rag/retriever.py               # + retrieve_for_case()
src/rag/generator.py               # + generate_case_answer() (imports PLAN_SECTIONS from src/clinical/intake.py); keep generate_grounded_answer
src/api/routes.py                  # _answer_turn → pipeline.answer_turn
src/evaluation/clinical_benchmark.py  # new: v2 case loading, scoring, report
scripts/run_clinical_benchmark.py  # new CLI (baseline|clinical)
evaluation/cases/clinical-v1.json  # new: 30 cases
tests/test_intake.py  tests/test_pipeline.py  tests/test_clinical_benchmark.py  # new
tests/test_retrieval.py  tests/test_generation.py  tests/test_api.py  # extended
```

**Structure Decision**: a new `src/clinical/` package holds the reasoning steps. Retrieval and prompt changes stay in their existing modules.

## Implementation Order

1. `ollama.chat` arguments and settings.
2. Benchmark: the case file, scoring and the CLI with the `baseline` pipeline. **Run and record the baseline.**
3. Intake and the ask/urgent path.
4. Differential and multi-query retrieval.
5. Case answer prompts and the plan template.
6. Wire the pipeline into routes. Run the full benchmark, compare, and check the SC-004 gate.

## Complexity Tracking

None.
