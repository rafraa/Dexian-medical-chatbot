# Implementation Plan: Codebase Hardening (Review Findings)

**Branch**: `001-codebase-hardening` | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-codebase-hardening/spec.md`

## Summary

Fix two confirmed bugs (NXML reading order, blank chat messages), remove per-request/per-file
re-initialization of Qdrant and the conversation store, parse each source once, and consolidate
duplicated logic (turn handling, Ollama HTTP, topic areas, titles) into single modules. Behavior
seen by the chat page is unchanged except: blank messages now return 422, Ollama outages return
503, explicit chat titles survive first-message edits, and model reasoning blocks are stripped.

## Technical Context

**Language/Version**: Python 3.11 (project venv)

**Primary Dependencies**: FastAPI, Pydantic v2, qdrant-client (local mode), pypdf; stdlib urllib

**Storage**: Qdrant local on-disk collection; SQLite chat history (`data/chat_history.sqlite3`)

**Testing**: pytest (53 existing tests, all mocked; no Ollama/Qdrant required)

**Target Platform**: Local Windows workstation (must stay OS-neutral)

**Project Type**: Local web service (FastAPI + static chat page) plus CLI scripts

**Performance Goals**: Qdrant opened once per process; each file parsed once; one SQLite read per
turn for context plus the write (no post-write reload)

**Constraints**: No new runtime dependencies; no external network calls; API shapes compatible with
`src/api/static/index.html`; `src/rag/teb` untouched

**Scale/Scope**: Single user, single process; ~20 source files touched

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How this plan complies |
|-----------|--------|------------------------|
| I. Source-Grounded Medical Safety | PASS | Fixes NXML order; drops ref-lists; removes prompt contradiction; strips `<think>` |
| II. Local-First & Private | PASS | No new services; Ollama stays the only endpoint |
| III. Validate at the Boundary | PASS | Shared `QuestionText` schema type; Ollama outage → 503 handler |
| IV. Efficient Resource Lifecycle | PASS | Shared Qdrant client + cached store; parse once; stale-chunk delete |
| V. Single Source of Truth | PASS | `src/llm/ollama.py`, `src/evaluation/topics.py`, route helpers, `_make_title` |
| VI. Test-Backed Changes | PASS | Regression test per bug; patch targets updated; full suite gate |

Post-design re-check: PASS (no violations; Complexity Tracking empty).

## Project Structure

### Documentation (this feature)

```text
specs/001-codebase-hardening/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/api.md
├── checklists/requirements.md
└── tasks.md            # created by /speckit-tasks
```

### Source Code (repository root)

```text
config/settings.py
src/
├── api/
│   ├── app.py               # + lifespan (close shared Qdrant), OllamaUnavailableError → 503
│   ├── routes.py            # thin handlers; _answer_turn, _build_sources, _turn_response
│   └── schemas.py           # QuestionText annotated type; optional create title
├── conversations/
│   ├── context.py           # ConversationContext dataclass
│   └── store.py             # title_is_auto column + migration; _make_title; writes return summary
├── evaluation/
│   └── topics.py            # NEW: CLINICAL_TOPIC_AREAS (single list)
├── ingestion/
│   ├── embedder.py          # uses src.llm.ollama.embed
│   └── parser.py            # order-preserving NXML walk; skip ref-list; parse once
├── llm/
│   ├── __init__.py          # NEW
│   └── ollama.py            # NEW: chat(), embed(), parse_json_content(), OllamaUnavailableError
├── rag/
│   ├── generator.py         # uses ollama.chat; consistent citation rule
│   └── retriever.py         # PureWindowsPath(...).name for titles
└── vector_db/
    ├── indexer.py           # shared client; delete stale chunks by source; parse once
    └── qdrant_client.py     # get_shared_client(), close_shared_client(), search lock
scripts/
├── generate_case_report.py      # topics + ollama.chat
├── run_guideline_evaluation.py  # topics + ollama.chat
└── index_supported_documents.py # one client for all files; tabs
tests/                            # new regression tests; patch targets → src.llm.ollama.urlopen
```

**Structure Decision**: Keep the existing single-project layout; add `src/llm/` for the model
client and `src/evaluation/topics.py` for shared topic data.

## Complexity Tracking

No violations.
