---
description: "Task list for 004 Library-Suggested Diagnoses"
---

# Tasks: Library-Suggested Diagnoses

**Input**: Design documents from `/specs/004-library-suggested-diagnoses/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/differential-json.md, contracts/check-candidates-cli.md, quickstart.md

**Tests**: required by constitution VI. Within each story, tests come before implementation. They monkeypatch `ollama.chat` and the search, so they need no Ollama and no real Qdrant.

**GPU rule**: tasks marked 🔥 use the GPU. Before each one, announce what runs, how long it takes and that the GPU will be busy, and check `nvidia-smi`. The benchmarks (T024 and T025) also need the user's explicit go-ahead. Stop the API server before any task that opens the library.

## Phase 1: Setup

- [X] T001 Create `evaluation/cases/manual-rare.json` with the Lemierre and porphyria manual cases: their patient text, hand-written clinical findings and expected names (data-model.md "Manual rare cases"). Lemierre expected names: "Lemierre syndrome", "Lemierre's syndrome", "septic thrombophlebitis of the internal jugular vein". Porphyria expected names: "acute intermittent porphyria", "acute porphyria", "acute hepatic porphyria".

## Phase 2: Foundational

- [X] T002 [P] Write tests for the new intake field in `tests/test_intake.py`. They cover cleaning, the cut at 10, and the fallback to `positives` when the field is missing or empty (data-model.md CaseRecord.clinical_findings).
- [X] T003 Add `clinical_findings` to the intake schema, the prompt (restate findings in clinical terms and keep the patient's words when there is no clear term), `CaseRecord`, and `parse_case_record` in `src/clinical/intake.py` (data-model.md CaseRecord.clinical_findings; FR-001; research R1).

**Checkpoint**: `pytest tests/test_intake.py` passes, and every other test stays green.

## Phase 3: User Story 1 - Rare diagnosis still considered (P1) 🎯 MVP

**Goal**: library chapters that match the case's findings are offered to the diagnosis step as candidates, which the step accepts or rejects.

**Independent test**: `scripts/check_candidates.py` reports a HIT for both manual cases (SC-001).

- [X] T004 [P] [US1] Write tests for `is_condition_title`, `normalize_name` and `suggest_candidates` in the new `tests/test_candidates.py`. They cover:
  - anatomy, procedure and TOC titles rejected
  - disease titles kept
  - "Lemierre's Syndrome" and "lemierre syndrome" sharing a key
  - the cut at the limit
  - `[]` for empty findings or a search error
  - `OllamaUnavailableError` re-raised
- [X] T005 [P] [US1] Write tests for the candidates block in the prompt and the rejection handling in `tests/test_differential.py`. They cover:
  - the block appears only when there are candidates
  - `rejected` is parsed
  - a candidate the model leaves unmentioned counts as rejected
  - a ranked name that is also rejected stays ranked
  - `source` is "library", "both" or "model"
- [X] T006 [US1] Implement `LibraryCandidate`, `is_condition_title`, `normalize_name` and `suggest_candidates` in the new `src/clinical/candidates.py`, using `search_chunks` (data-model.md LibraryCandidate.name, LibraryCandidate.key, LibraryCandidate.source, LibraryCandidate.score; research R2–R4; FR-002, FR-003, FR-007, FR-008).
- [X] T007 [US1] Extend `build_differential(record, candidates=())` in `src/clinical/differential.py`, following contracts/differential-json.md:
  - list the numbered findings and the library candidates in the user message
  - extend the schema with `rejected`
  - return a `DifferentialResult` (data-model.md DifferentialResult.entries, DifferentialResult.rejected, DifferentialResult.library_candidates; DifferentialEntry.source)
- [X] T008 [US1] Wire it into `src/clinical/pipeline.py`:
  - `suggest_candidates(record.clinical_findings)` runs before `build_differential` on personal-case answering turns only (not on ask turns)
  - retrieval uses `result.entries` names
  - `TurnResult.differential` keeps the entries
  - on any candidate failure, continue with `[]` (FR-009, FR-010)
- [X] T009 [US1] Update the pipeline tests in `tests/test_pipeline.py`:
  - candidates are passed through
  - no candidate search on ask turns
  - a candidate-search failure still produces an answer
- [X] T010 [US1] Update every caller of `build_differential` to `.entries`: `src/evaluation/clinical_benchmark.py`, `src/api/routes.py` (if it uses it) and `scripts/`. Grep for `build_differential(`.
- [X] T011 [US1] Implement `scripts/check_candidates.py` per contracts/check-candidates-cli.md: stored findings by default, `--live` runs `assess_turn` first, and the exit code is 0 only when every case is a HIT (research R7).

**Checkpoint**: the full test suite passes.

## Phase 4: User Story 2 - The unifying diagnosis ranks first (P1)

**Goal**: the order of the diagnoses comes from the per-finding marks.

**Independent test**: unit tests for `rank_by_coverage` (SC-006).

- [X] T012 [P] [US2] Write tests for `rank_by_coverage` and the marks parsing in `tests/test_differential.py`. They cover:
  - 6 findings explained beats 2
  - on equal counts, no contradiction beats a contradiction
  - a full tie keeps the model's order
  - with no marks at all, the model's order is kept
  - out-of-range or non-int numbers are dropped
  - a number in both lists counts only as a contradiction
  - `supporting` and `conflicting` are derived from the marks
- [X] T013 [US2] Add `explains` and `contradicts` to the schema, the prompt and `DifferentialEntry` in `src/clinical/differential.py`. Implement the parsing, the derived `supporting` and `conflicting`, and `rank_by_coverage`. Apply the ranking in `build_differential` before the cut at `MAX_ENTRIES` (data-model.md DifferentialEntry.explains, DifferentialEntry.contradicts, DifferentialEntry.supporting, DifferentialEntry.conflicting; "Coverage ranking"; FR-005, FR-006).
- [X] T014 [US2] Remove the prompt sentence asking the model to rank the unifying diagnosis first, because the code now ranks. Keep the instruction to consider one condition that explains everything, in `src/clinical/differential.py`.

**Checkpoint**: the full test suite passes.

## Phase 5: User Story 3 - Patient wording matched to medical wording (P2)

**Goal**: the restated findings carry clinical terms into the searches.

**Independent test**: the T020 `--live` check shows the clinical terms for both cases.

- [X] T015 [US3] Add two examples to the intake prompt in `src/clinical/intake.py`: "arms and thighs weak" → "proximal muscle weakness", and "sodium 128" → "hyponatremia (Na 128)". Use general examples that do not name either manual case's diagnosis. Add a test in `tests/test_intake.py` that the prompt contains the restating rule.

## Phase 6: User Story 4 - Measured, safe and not much slower (P2)

**Goal**: before and after results on the fixed benchmark.

**Independent test**: comparison tables in `specs/004-library-suggested-diagnoses/benchmark.md`.

- [X] T016 [P] [US4] Write tests in `tests/test_clinical_benchmark.py`:
  - `library_candidates` and `candidate_hit` are recorded per case
  - `candidate_hit` uses the synonym matcher
  - it is null when there is no expected diagnosis
  - `candidate_recall` per category in the summary
- [X] T017 [US4] Record `library_candidates` and `candidate_hit` per case, and `candidate_recall` per category, in `src/evaluation/clinical_benchmark.py` (data-model.md "Benchmark case record" library_candidates, candidate_hit; research R8).
- [X] T018 [US4] Make sure the benchmark report prints the mean answer time per category, for SC-005, in `src/evaluation/clinical_benchmark.py`. Add it if it is missing.

## Phase 7: Validation and measurement

- [X] T019 Run the full test suite: `.venv\Scripts\python -m pytest -q`. Confirm `src/rag/teb` is unchanged (`git status src/rag/teb`, FR-015).
- [X] T020 🔥 Stop the server, then run `QDRANT_PATH=qdrant_data_full scripts/check_candidates.py`, which takes seconds of embedding. Then run it with `--live` (about 1 minute of GPU; announce it first). Record both outputs in `specs/004-library-suggested-diagnoses/benchmark.md` (SC-001, FR-012). — **Result: 0/2 MISS, see benchmark.md**
- [X] T021 If T020 misses a case, adjust the title filter or the search limit (research R2 and R3) and re-run T020. Record the change. — **Probed 6 alternatives; none reliable for both; see benchmark.md**
- [ ] T022 Restart the server on the full library for the user's manual test with both cases (quickstart §4). Record the outcome.
- [ ] T023 Record the "before" reference in `benchmark.md`: 003's T017 report if it exists; otherwise T024.
- [ ] T024 🔥 Needs the user's go-ahead. If 003's T017 has not run, run the "before" benchmark on `qdrant_data_full` with the pre-004 code. Use `git stash` or a worktree; about 70 minutes. This run also completes 003's T017.
- [ ] T025 🔥 Needs the user's go-ahead. Run the "after" benchmark on `qdrant_data_full` with this feature; about 70 minutes.
- [ ] T026 Compare the runs in `benchmark.md`: top-3 per category (SC-002, SC-003), candidate recall, the safety gate per category (SC-004) and the mean answer time (SC-005). Give a verdict per success criterion.

## Dependencies

- T001 comes before T011 and T020.
- T002 → T003 comes before everything that reads `clinical_findings` (T006 onwards).
- In US1: T004 and T005 come first (tests), then T006 → T007 → T008 → T009 and T010, then T011.
- US2 (T012 → T013 → T014) builds on T007 (the shared differential module), so it runs after US1.
- US3 (T015) needs only T003.
- In US4: T016 → T017 → T018. These can run any time after T008.
- Phase 7 needs all of the above. T024 and T025 need the user's go-ahead.

## Parallel examples

- Phase 2 with US1: T002, T004 and T005, three test files, written together.
- US2 with US4: T012 and T016 (different test files).

## Implementation strategy

- **MVP**: Phases 1–3 (US1). Library candidates reach the diagnosis step, which is the change that should catch Lemierre and porphyria. It can be checked with T020 in seconds.
- **Next**: US2 (ranking) and US3 (restating examples), then US4 (measurement).
- **Last**: the GPU benchmarks, only with the user's go-ahead.

## Status (2026-12-09)

Deferred after T021. The library search and coverage ranking are off by default (`LIBRARY_CANDIDATES`, `COVERAGE_RANKING`). T022–T026 are not run. See benchmark.md, section "Decision".
