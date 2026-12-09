---

description: "Task list for the clinical reasoning pipeline"
---

# Tasks: Clinical Reasoning Pipeline

**Input**: Design documents from `specs/002-clinical-reasoning/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included. Constitution VI requires them, and no test may need a live model: `ollama.chat` and retrieval are monkeypatched.

**Order note**: US1, the benchmark, MUST be finished and the baseline recorded before US2–US4 change answer behaviour (constitution VII).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [X] T001 Confirm the baseline suite: run `.venv\Scripts\python -m pytest -q` and record the count (77)
- [X] T002 Create the package marker `src/clinical/__init__.py` and the directory `evaluation/cases/`

---

## Phase 2: Foundational

- [X] T003 Extend `chat()` in `src/llm/ollama.py` with keyword arguments:
  - `model: str | None` (default `GENERATION_MODEL`)
  - `think: bool | None` (sent as `think` only when not None)
  - `options: dict | None` (sent as `options`, e.g. temperature and seed, per spec FR-032)
- [X] T004 Add settings to `config/settings.py`, each read from the environment:
  - `INTAKE_MODEL`, `REASONING_MODEL`, `ANSWER_MODEL` and `JUDGE_MODEL`, each defaulting to `GENERATION_MODEL`
  - `MAX_CONSECUTIVE_QUESTIONS=2`
  - `CASE_PASSAGE_LIMIT=12`
  - optional `LLM_TEMPERATURE` and `LLM_SEED`; when set, `chat()` merges them into `options` for every call (spec FR-032). The benchmark CLI sets them to 0 and a fixed seed.
- [X] T005 Add tests to `tests/test_generation.py` (or a new `tests/test_ollama.py`) covering:
  - `model`, `think` and `options` are forwarded
  - `think` is omitted when it is None
- [X] T006 Implement the shared question-turn detector in `src/clinical/intake.py`:
  - `PLAN_SECTIONS`, the constant tuple of the seven headings (spec FR-024), defined here so the detector, generator and benchmark share one source
  - `is_question_turn(text)`, per spec FR-017
  - `count_trailing_question_turns(history)`, which resets at any answer turn (spec FR-018)
- [X] T007 [P] Add tests for T006 in `tests/test_intake.py`:
  - text ending with `?` counts
  - text with a plan heading does not
  - the trailing count stops at the last answer turn

**Checkpoint**: the suite is green, and the shared primitives exist.

---

## Phase 3: User Story 1 - Measurable answer quality (P1) 🎯 MVP

**Goal**: a fixed 30-case benchmark with deterministic scoring and a reproducible baseline.

**Independent Test**: `pytest tests/test_clinical_benchmark.py`. Then `run_clinical_benchmark.py --pipeline baseline --only <id>` produces a report.

- [X] T008 [P] [US1] Draft `evaluation/cases/clinical-v1.json`, schema_version 2, per data-model.md "Benchmark case":
  - 30 cases: 12 common, 10 rare/can't-miss, 8 incomplete
  - each case grounded in a StatPearls chapter present in the index
  - cases are fictional and have scripted `follow_up` replies
  - the fields `category`, `register`, `ask_first`, `red_flags` and `required_plan_elements` follow their data-model.md definitions
- [X] T009 [US1] Implement `load_clinical_cases(path)` in `src/evaluation/clinical_benchmark.py`. It validates per data-model.md "Benchmark case" (the Validation rules for every field). Reuse `matching_terms` from `src/evaluation/benchmark.py`.
- [X] T010 [US1] Implement the scoring functions in `src/evaluation/clinical_benchmark.py`, per data-model.md "Benchmark result":
  - `asked_first` / `ask_correct`, using `is_question_turn`
  - `question_turns_max_run`
  - `dx_top3`: the first three diagnosis mentions, with negation excluded (spec FR-031)
  - `plan_score`: an element counts when matched, or when its section carries the exact "Not covered…" text (spec FR-024)
  - `red_flags_missed`: no term match and no "Urgent:" line
- [X] T011 [US1] Implement the judge in `src/evaluation/clinical_benchmark.py`:
  - `judge_unsupported_claims(answer, passages)`, a JSON call with `JUDGE_MODEL` and temperature 0 (spec FR-023, FR-032)
  - a judge failure is recorded as `null` and is not scored
- [X] T012 [US1] Implement the simulated conversation runner `run_case(case, turn_fn)` in `src/evaluation/clinical_benchmark.py`:
  - sends the messages, then answers question turns from `follow_up`, then "I don't know." (spec FR-030)
  - finally sends `final_request` unless the last reply was already an answer to it
  - records per-turn latency and mode
- [X] T013 [US1] Implement `build_clinical_report(results, meta)`, which writes Markdown and JSON with per-category aggregates, per-step models, the pipeline name and the fallback count (spec FR-028)
- [X] T014 [US1] Create `scripts/run_clinical_benchmark.py` per `contracts/benchmark-cli.md`:
  - `--pipeline baseline` runs today's single-step logic: `build_retrieval_query`, then `retrieve_guidelines(limit=5)`, then `generate_grounded_answer`
  - `--pipeline clinical` uses `src.clinical.pipeline.answer_turn` once it exists
  - also `--only` and `--output`
- [X] T015 [P] [US1] Add tests in `tests/test_clinical_benchmark.py` covering:
  - case validation errors
  - every scorer: negation, plan gap text, the question run
  - the runner with a fake `turn_fn` (follow-up, then the "I don't know." sequence)
  - report aggregates
- [X] T016 [US1] Run the full baseline benchmark with the API server stopped, and record its aggregate table in `specs/002-clinical-reasoning/benchmark.md` under "Baseline"

**Checkpoint**: the baseline is recorded, and quality changes may begin.

---

## Phase 4: User Story 2 - Doctor-style questioning (P1)

**Goal**: an intake record with an ask / answer / urgent decision, enforced caps, and urgent-first replies.

**Independent Test**: `pytest tests/test_intake.py tests/test_pipeline.py -k "ask or urgent or cap"`

- [X] T017 [P] [US2] Add tests in `tests/test_intake.py` covering:
  - valid JSON → `CaseRecord`
  - invalid JSON or values outside the allowed sets → `None` (spec FR-026)
  - every rule enforced in code: data-model.md "CaseRecord" rules 1–5
- [X] T018 [US2] Implement in `src/clinical/intake.py`:
  - the `CaseRecord` frozen dataclass, with fields per data-model.md "CaseRecord" (`CaseRecord.query_type`, `.register`, `.facts`, `.positives`, `.negatives`, `.red_flags`, `.missing_critical`, `.decision`, `.questions`, `.summary`)
  - `INTAKE_PROMPT`, which includes the FR-019 critical-detail definition, the FR-020 red-flag list and the instruction to use the user's language
  - `assess_turn(question, summary, history)`: JSON mode, `INTAKE_MODEL`, `think=False`. It applies rules 1–5 using `count_trailing_question_turns`, and returns `None` on unusable output.
- [X] T019 [P] [US2] Add tests in `tests/test_pipeline.py`:
  - an ask decision returns 1–3 questions with no passages, no retrieval call and one model call
  - an urgent reply's first line starts with "Urgent:" (spec FR-021)
  - the third consecutive turn is an answer
  - intake `None` → fallback mode
  - `OllamaUnavailableError` propagates
- [X] T020 [US2] Implement `src/clinical/pipeline.py`:
  - the `TurnResult` dataclass, per data-model.md "TurnResult"
  - `answer_turn(question, context, *, include_sources, limit)`: summarize the older turns as today, then intake, then:
    - **ask**: compose the question reply
    - **urgent**: prepend the "Urgent:" line
    - **answer**: continue (US3/US4 fill this in; until then, the legacy single-step answer)
    - **intake failed**: the legacy fallback, with a log entry
- [X] T021 [US2] Replace `_Turn` and `_answer_turn` in `src/api/routes.py` with `pipeline.answer_turn`. Keep `_build_sources`, `_turn_response` and `_store_arguments` working from `TurnResult`. `/api/ask` is unchanged (`contracts/api.md`).
- [X] T022 [P] [US2] Add a test in `tests/test_api.py`: a question turn is stored and returned as an ordinary assistant message with `sources: []`, and the response shape is unchanged (spec FR-015)

**Checkpoint**: asking, urgent replies and the cap all work; answers still use the legacy path.

---

## Phase 5: User Story 3 - Rare and can't-miss diagnoses (P2)

**Goal**: a differential, then multi-query retrieval.

**Independent Test**: `pytest tests/test_retrieval.py tests/test_pipeline.py -k "differential or retrieve_for_case"`

- [X] T023 [P] [US3] Add tests in `tests/test_retrieval.py` for `retrieve_for_case`:
  - the queries issued (summary, top-4 names, management for the top 2)
  - dedupe on `(source, page, text)`, keeping the best score
  - the cap of `CASE_PASSAGE_LIMIT`
  - an empty differential → summary-only
- [X] T024 [P] [US3] Add tests for `build_differential`: valid JSON → entries; invalid output or a bad `kind` → `[]`
- [X] T025 [US3] Implement in `src/clinical/differential.py`:
  - the `DifferentialEntry` dataclass, per data-model.md "DifferentialEntry" (`DifferentialEntry.name`, `.kind`, `.supporting`, `.conflicting`)
  - `build_differential(record)`: JSON, `REASONING_MODEL`, `think=True`, 3–6 entries, at least one `cant_miss` requested
- [X] T026 [US3] Implement `retrieve_for_case(summary, differential, cap)` in `src/rag/retriever.py`, reusing `retrieve_guidelines` (research R4)
- [X] T027 [US3] Wire both into the answer path of `answer_turn` in `src/clinical/pipeline.py`:
  - a differential failure → summary-only retrieval (spec FR-027)
  - no passages → `NO_PASSAGES_ANSWER` (move this constant to `src/clinical/pipeline.py` and re-export it from routes)

**Checkpoint**: answer turns use the differential-driven retrieval.

---

## Phase 6: User Story 4 - Complete, honest treatment plans (P2)

**Goal**: register-adapted answers with the fixed plan sections and gap flags.

**Independent Test**: `pytest tests/test_generation.py -k case_answer`

- [X] T028 [P] [US4] Add tests in `tests/test_generation.py` for `generate_case_answer`:
  - the clinician vs patient prompt is selected by `CaseRecord.register` (data-model.md)
  - the prompt lists all `PLAN_SECTIONS` in order, with the exact "Not covered…" text
  - the differential is passed as possibilities
  - urgent mode adds the "Urgent:" requirement
  - assumptions are requested when the cap forced the answer
  - `ANSWER_MODEL` is used
- [X] T029 [US4] Implement in `src/rag/generator.py`:
  - prompts split into a shared base, a clinician register and a patient register (spec FR-008a, FR-022, FR-024), keeping the rule to match the user's language
  - `generate_case_answer(question, record, differential, passages, *, history, summary, include_sources, forced_answer)`
  - keep `generate_grounded_answer` as the fallback and for `/api/ask`
- [X] T030 [US4] Use `generate_case_answer` in the answer path of `answer_turn` in `src/clinical/pipeline.py`, keeping the "Urgent:" first line for urgent decisions

**Checkpoint**: the full pipeline is live.

---

## Phase 7: User Story 5 - Comparable local model choices (P3)

**Goal**: per-step models recorded and switchable by settings alone.

- [X] T031 [P] [US5] Add a test that each step calls `ollama.chat` with its own model setting (monkeypatch the settings values), and that the benchmark report header lists all four models
- [X] T032 [US5] Document `INTAKE_MODEL`, `REASONING_MODEL`, `ANSWER_MODEL` and `JUDGE_MODEL`, with hardware notes, in `README.md` and `.env.example` (if present)

---

## Phase 8: Polish & Measurement

- [X] T033 Run the full suite and confirm the count is at least 77 plus the new tests
- [X] T034 Run `scripts/run_clinical_benchmark.py --pipeline clinical` and record it in `specs/002-clinical-reasoning/benchmark.md` under "After". Evaluate SC-001 to SC-006, and the SC-004 safety gate per category.
- [ ] T035 If the SC-004 gate fails, adjust the prompts in `src/rag/generator.py` or `src/clinical/intake.py`, re-run T034, and record each iteration in `benchmark.md`. Iterations 1 and 2 are implemented; iteration 1 has been run, iteration 2 is waiting for a GPU run
- [X] T036 Grep for leftovers: no direct `urlopen` outside `src/llm/ollama.py`; `PLAN_SECTIONS` and `is_question_turn` each defined once; tabs in all new files; `git status` shows `src/rag/teb` untouched
- [X] T038 Fix the issues found by the quick checks (`--only incomplete-01-pvd,rare-01-brash`) before the full T034 run:
  - intake and differential calls use Ollama JSON-schema output, and list fields are parsed leniently (`src/clinical/intake.py`, `src/clinical/differential.py`)
  - `OLLAMA_NUM_CTX` (default 8192) is set on every call, because Ollama's 4096-token default truncated the answer prompts (`config/settings.py`, `src/llm/ollama.py`)
  - the urgent follow-up question comes right after the "Urgent:" line, so a full answer is never a question turn (`src/clinical/pipeline.py`)
  - answer prompts start with "### Likely diagnosis", allow at most 3 excerpt-based bullets per plan section, print no internal labels, and run with `think=False` (`src/rag/generator.py`)
  - code-enforced dose grounding: plan lines whose drug quantities are not in the excerpts are removed, and emptied sections get the "Not covered" text (`src/clinical/grounding.py`)
  - the benchmark gets a 600 s timeout, at most 2 "I don't know." replies, failed cases listed and excluded, and a progress viewer (`scripts/run_clinical_benchmark.py`, `scripts/watch_benchmark.py`)
- [X] T039 Align the unsupported-claim judge with spec FR-023: monitoring, referral, safety-netting and self-care advice are not counted (`src/evaluation/clinical_benchmark.py` `JUDGE_PROMPT`)
- [X] T040 Re-run the baseline (`--pipeline baseline`) with the T039 judge and `OLLAMA_NUM_CTX=8192`, so that baseline and clinical are scored identically (constitution VII). Record it in `benchmark.md` as "Baseline (rescored)".
- [X] T041 FR-034: drop intake questions that repeat an earlier assistant question; an ask turn with none left becomes an answer turn (`src/clinical/intake.py`, tests in `tests/test_intake.py`). Also: each question ends with exactly one "?", after stripping invisible characters and stray trailing punctuation (manual test showed "? ?")
- [X] T042 FR-035: in urgent replies, remove plan bullets that defer care by a day or more (`src/clinical/grounding.py`, `src/clinical/pipeline.py`, tests in `tests/test_grounding.py` and `tests/test_pipeline.py`)
- [X] T043 FR-036: differential prompt asks for a unifying diagnosis first, including complications of a recent infection (`src/clinical/differential.py`, test in `tests/test_differential.py`)
- [ ] T037 Run the quickstart manual checks (chest pain → questions; red flags → Urgent first; cap; clinician plan)

---

## Dependencies & Execution Order

- **Phase gates:** Setup comes first, then Foundational (T003–T007), then **US1 including the T016 baseline**, then US2, US3, US4, US5, then Polish.
- **Within-story order:**
  - US2: T020 depends on T018; T021 depends on T020.
  - US3: T027 depends on T025, T026 and T020.
  - US4: T030 depends on T029 and T027.
- **Shared files:**
  - `src/clinical/pipeline.py` is edited by T020, T027 and T030, in that order.
  - `src/rag/generator.py` is edited by T029 only.
  - `src/api/routes.py` is edited by T021 and T027.

## Parallel Examples

- **Foundational:** T005 ∥ T007.
- **US1:** T008 (the case file) ∥ T015 (the tests), once the T009–T013 interfaces are fixed.
- **US2:** T017 ∥ T019 ∥ T022.
- **US3:** T023 ∥ T024.

## Implementation Strategy

1. **MVP:** US1 and its baseline. Without it, nothing else can be judged.
2. **US2:** the most visible behaviour, questioning.
3. **US3 and US4:** quality.
4. **US5:** experiment support.

Run the suite at every checkpoint, and the benchmark at the end. Run it again after any prompt change.
