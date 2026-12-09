---
description: "Task list for 003 Full StatPearls Reference Library"
---

# Tasks: Full StatPearls Reference Library

**Input**: Design documents from `/specs/003-full-statpearls-index/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: required by constitution VI. Tests come before implementation within each story and use a fake client and embedder, with no Ollama and no real Qdrant.

**GPU rule**: tasks marked 🔥 use the GPU. Before each one, announce it (what runs, how long, GPU busy) and check `nvidia-smi`. T014 and T016 also need the user's explicit go-ahead (FR-008).

## Phase 1: Setup

- [X] T001 Finish the download and check its size against the published size (2,068,996,965 bytes) at `data/raw_documents/statpearls-full/statpearls_NBK430685.tar.gz` (FR-001)
- [X] T002 Confirm `qdrant_data_full/` and `data/raw_documents/statpearls-full/` are git-ignored by the existing patterns in `.gitignore`, and add them if not
- [X] T003 Record the before-library counts (chunks and sources of `qdrant_data`) in `specs/003-full-statpearls-index/benchmark.md` (FR-002)

## Phase 2: Foundational

- [X] T004 [P] Test: unsafe archive members (absolute path, `..`, links) are refused, and only `*.nxml` members are extracted, flattened to file names, in `tests/test_extract_statpearls.py`
- [X] T005 Implement `scripts/extract_statpearls.py ARCHIVE DEST` per `contracts/cli.md` (research R5)
- [X] T006 Extract the archive to `data/raw_documents/statpearls-full/nxml/` and record the chapter count. Check that the 747 already-indexed file names are a subset of it (FR-004 assumption)

## Phase 3: User Story 2 (P1), safe and reversible library change

**Goal**: build into a separate library and never write to `qdrant_data`.

**Independent test**: the `qdrant_data` counts are unchanged after a build.

- [X] T007 [P] [US2] Test: `index_file(..., replace_existing=False)` upserts without calling `client.delete`, and the default still deletes first, in `tests/test_indexer.py`
- [X] T008 [US2] Add `replace_existing: bool = True` to `index_file` in `src/vector_db/indexer.py` (research R2)
- [X] T009 [P] [US2] Test: the manifest gets a line per indexed file; with `--resume`, files already listed are skipped; with `--fresh`, `replace_existing=False` is passed; in `tests/test_index_script.py`
- [X] T010 [US2] Add `--fresh` and `--resume` (manifest `<QDRANT_PATH>/index-manifest.jsonl`, data-model.md ManifestEntry) and the end-of-run IndexingRunReport to `scripts/index_supported_documents.py`

## Phase 4: User Story 3 (P2), know the cost before the GPU is busy

- [X] T011 [P] [US3] Test: progress line format and ETA from the running average; `--sample N` reports a SampleEstimate (seconds per file × total files) and removes its temporary library; in `tests/test_index_script.py`
- [X] T012 [US3] Add per-file progress and `--sample N` to `scripts/index_supported_documents.py` (research R4, contracts/cli.md)
- [X] T013 🔥 [US3] Run `--sample 50` (re-run after cross-file batching, research R8). Record the sample size, duration and full-build estimate in `benchmark.md`. Report it to the user and wait for the go-ahead

## Phase 5: User Story 1 (P1), answers draw on the whole collection

**Independent test**: the Lemierre spot-check.

- [X] T014 🔥 [US1] Stop the API server, then run the full build with `QDRANT_PATH=qdrant_data_full --fresh --resume`. Record the IndexingRunReport and the actual time against the estimate (SC-001, SC-007)
- [X] T015 [US1] Lemierre spot-check against both libraries; record the top-5 titles (SC-002, FR-014, research R7)

## Phase 6: User Story 4 (P2), measured effect on quality

- [ ] T016 🔥 [US4] Benchmark "before": `QDRANT_PATH=qdrant_data`, `--pipeline clinical`. Also record it in `specs/002-clinical-reasoning/benchmark.md` as T035 iteration 2
- [X] T017 🔥 [US4] Benchmark "after": `QDRANT_PATH=qdrant_data_full`, `--pipeline clinical`, with identical code and settings — **done 2026-12-09, see benchmark.md; T016 not run, so compared against 002 iteration 1**
- [ ] T018 [US4] Compare per category in `benchmark.md`: plan score, rare top-3, FR-023 unsupported claims, missed red flags; give the safety-gate verdict (SC-003 to SC-005)

## Phase 7: Polish

- [ ] T019 Rollback check: the `qdrant_data` counts still equal 21,144 chunks and 747 sources (SC-006)
- [ ] T020 [P] README: how to build the full library, switch with `QDRANT_PATH`, and roll back; note that the build requires a re-index (constitution workflow)
- [ ] T021 Full `pytest` suite green; `git status` shows `src/rag/teb` untouched

## Dependencies

- Setup (T001–T003) comes before Foundational (T004–T006).
- US2 (T007–T010) and the US3 code (T011–T012) come before the timed sample (T013).
- T013 and the user's go-ahead come before the full build (T014), and T014 before the spot-check (T015).
- The "before" benchmark (T016) can run any time the server is stopped. The "after" benchmark (T017) needs T014.
- T018 needs T016 and T017.

## Parallel opportunities

- T004, T007, T009 and T011 are separate test files or sections, and can be written together.
- T020 can be written while GPU tasks run.

## Implementation strategy

The MVP is US2 + US3 + US1 (T001–T015): a library that has Lemierre, built safely, with a known cost. US4 (benchmarks) decides whether to switch the app to it.

## Status (2026-12-10)

Closed by the user after T017. T016 and the strict T018 comparison were not run; see benchmark.md, "Decision".
