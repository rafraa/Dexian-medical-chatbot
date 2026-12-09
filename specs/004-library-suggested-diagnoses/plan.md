# Implementation Plan: Library-Suggested Diagnoses

**Branch**: `004-library-suggested-diagnoses` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-library-suggested-diagnoses/spec.md`

## Summary

The diagnosis step gets candidates from the library as well as from the model's memory, and the ranking moves from the model into code.

1. **Clinical findings (FR-001)**: the intake step, which already runs once per turn and returns JSON, gains one field, `clinical_findings`: the case's findings restated in clinical terms. No extra model call (research R1).
2. **Library candidates (FR-002, FR-003, FR-007, FR-008)**: a new module, `src/clinical/candidates.py`, searches the library with the clinical findings, keeps the best chapter per source, filters out titles that do not name a condition, normalises and dedupes names, and returns up to 5 candidates. This is one embedding call and one local search, with no chat model.
3. **Marked differential (FR-004 to FR-006)**: the differential prompt lists the numbered findings and the library candidates. The model returns, per diagnosis, the numbers of the findings it explains and contradicts, plus the library candidates it rejects. `rank_by_coverage` orders the entries in code.
4. **Pipeline (FR-009, FR-010)**: `answer_turn` calls `suggest_candidates` before `build_differential`. Every new step falls back to today's behaviour on failure. Retrieval and answer generation are unchanged and use the ranked names.
5. **Measurement (FR-012, FR-013)**: a check script runs the candidate search for the two manual cases, and the benchmark report records each case's library candidates and whether the expected diagnosis was among them.

## Technical Context

**Language/Version**: Python 3.11 (tabs)

**Primary Dependencies**: existing only: Ollama (`qwen3:8b` chat, `bge-m3` embeddings), qdrant-client in local mode, and Pydantic v2. No new dependencies.

**Storage**: no new storage. Library suggestions come from the active library (`QDRANT_PATH`). The two manual cases are stored as a small JSON file, `evaluation/cases/manual-rare.json`.

**Testing**: pytest with `ollama.chat` and the search monkeypatched (constitution VI). The tests cover:
- the title filter
- name normalisation and dedupe
- coverage ranking (SC-006)
- marked-differential parsing and its fallbacks
- the pipeline wiring
- the intake field

**Target Platform**: Windows 11 laptop, RTX 3070 (8 GB), 16 GB RAM.

**Project Type**: local web service (FastAPI) and CLI scripts.

**Performance Goals**: an answering turn gets no more than 30 s slower (SC-005). The expected cost is one extra library search (under 1 s once the library is loaded) and a longer differential output (estimated +5 to 15 s).

**Constraints**:
- Local only (II).
- Never modify `src/rag/teb`.
- Warn before GPU-heavy runs: the two benchmarks, plus the short `--live` check.
- The server and scripts cannot open the library at the same time: local Qdrant allows one process.

**Scale/Scope**: about 6 source files changed or added, about 25 new tests, 30 benchmark cases and 2 manual cases.

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| I. Source-Grounded Medical Safety | Grounding filters and the answer template are unchanged (FR-011). Candidates only steer which passages are retrieved. Everything stated in the answer still comes from passages. | PASS |
| II. Local-First & Private | Same local models and library; no network. | PASS |
| III. Validate at the Boundary | The new model output (marks, rejections, `clinical_findings`) is validated: out-of-range numbers are dropped and anything unusable falls back (FR-009). | PASS |
| IV. Efficient Resource Lifecycle | Uses the shared Qdrant client and the existing embedding call; adds no new long-lived resources. | PASS |
| V. Single Source of Truth | One search path (`search_chunks`), one differential function, and one ranking function used by both the pipeline and the benchmark. | PASS |
| VI. Test-Backed Changes | Every new function gets unit tests without Ollama or Qdrant. | PASS |
| VII. Measured Answer Quality | Before and after benchmarks on identical cases, library and settings, with the safety gate per category (SC-004). | PASS (the benchmarks are tasks) |

Post-design re-check: PASS. No violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/004-library-suggested-diagnoses/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── differential-json.md
│   └── check-candidates-cli.md
├── checklists/requirements.md
└── tasks.md            (from /speckit-tasks)
```

### Source Code (repository root)

```text
src/clinical/
├── candidates.py        NEW: clinical_query, is_condition_title, normalize_name, suggest_candidates
├── intake.py            + clinical_findings field (schema, prompt, CaseRecord, parser)
├── differential.py      numbered findings + library candidates in prompt; explains/contradicts/rejected; rank_by_coverage
└── pipeline.py          suggest_candidates → build_differential(record, candidates)
src/evaluation/
└── clinical_benchmark.py  + library_candidates, candidate_hit per case; candidate recall per category
scripts/
└── check_candidates.py  NEW: SC-001 offline check (stored findings; --live runs intake)
evaluation/cases/
└── manual-rare.json     NEW: Lemierre + porphyria manual cases with expected diagnoses
tests/
├── test_candidates.py   NEW
├── test_differential.py + marks, ranking, rejection, fallback
├── test_intake.py       + clinical_findings
├── test_pipeline.py     + candidates wired, fallback on failure
└── test_clinical_benchmark.py + candidate recall
```

**Structure Decision**: single project. The new logic sits beside the other clinical steps in `src/clinical/`.

## Complexity Tracking

None.
