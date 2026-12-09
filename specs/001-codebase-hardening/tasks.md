---

description: "Task list for codebase hardening"
---

# Tasks: Codebase Hardening (Review Findings)

**Input**: Design documents from `specs/001-codebase-hardening/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/api.md, quickstart.md

**Tests**: Included. Constitution Principle VI requires a regression test for every bug fix.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story the task belongs to (US1–US4)

## Phase 1: Setup

- [X] T001 Confirm baseline: run `.venv\Scripts\python -m pytest -q` from the repo root and record the passing count (53)

---

## Phase 2: Foundational (blocks all stories)

- [X] T002 Create the package marker `src/llm/__init__.py`
- [X] T003 Implement `src/llm/ollama.py` per research.md R4/R5: `OllamaUnavailableError(RuntimeError)`, `_post(path, payload, timeout)` (urllib; `URLError` that is not an `HTTPError`, `TimeoutError` or `ConnectionError` → `OllamaUnavailableError`; `HTTPError` → `RuntimeError` with status and body excerpt), `chat(messages, *, response_format=None, timeout=120)` returning stripped content with `<think>…</think>` removed (empty → `RuntimeError`), `embed(texts, *, timeout=120)` returning the `embeddings` list, `parse_json_content(content, label)` (JSON object or `RuntimeError`)
- [X] T004 Refactor `src/ingestion/embedder.py` to call `ollama.embed` (keep batching and dimension checks)
- [X] T005 Refactor `src/rag/generator.py` to call `ollama.chat`; delete `_send_chat_request`
- [X] T006 Update the patch targets in `tests/test_generation.py` and `tests/test_embedder.py` from module `urlopen` to `src.llm.ollama.urlopen`; run the suite

**Checkpoint**: the Ollama client is in one module and the suite is green.

---

## Phase 3: User Story 1 - Faithfully ingested text (P1) 🎯 MVP

**Goal**: NXML text in document order with no ref-lists; each file parsed once; no stale chunks.

**Independent Test**: `pytest tests/test_ingestion_formats.py tests/test_indexer.py`

- [X] T007 [P] [US1] Add regression tests to `tests/test_ingestion_formats.py`: inline `<italic>` keeps "Give aspirin 75 mg daily." before the next paragraph; `<ref-list>` text is excluded; `extract_document_pages` on PDF/XML reads the file once (count `PdfReader`/`ET.parse` calls via monkeypatch)
- [X] T008 [P] [US1] Add tests to `tests/test_indexer.py`: `index_file` deletes existing points for the same `source` before upserting, and still deletes when the file yields zero chunks; the delete happens after a successful embed
- [X] T009 [US1] Rewrite `_extract_nxml_text` in `src/ingestion/parser.py` as an order-preserving walk with an inline-tag set and `ref-list` skipping (research.md R1)
- [X] T010 [US1] Restructure `src/ingestion/parser.py` so `extract_document_pages` opens a PDF once (metadata and pages from one `PdfReader`) and parses XML once (metadata and text from one root); collapse the identical txt/xml/html single-page branches into one helper; keep `extract_document_metadata(path)` public for the backfill script
- [X] T011 [US1] In `src/vector_db/indexer.py` `index_file`: embed first, then delete points by `source` filter (when the collection exists), then upsert (research.md R6)

**Checkpoint**: US1 tests pass.

---

## Phase 4: User Story 2 - Consistent validation and clear failures (P1)

**Goal**: Blank questions → 422 everywhere; Ollama outage → 503; consistent citation prompt; no `<think>` in answers.

**Independent Test**: `pytest tests/test_api.py tests/test_generation.py`

- [X] T012 [P] [US2] Add tests to `tests/test_api.py`: whitespace question → 422 for `/api/ask`, send and edit, with no messages stored; `OllamaUnavailableError` raised from generation → 503 with the readable message from contracts/api.md
- [X] T013 [P] [US2] Add tests to `tests/test_generation.py`: with `include_sources=True` the system prompt has no "Do not use source labels" rule; `<think>x</think>Answer` returns "Answer"; an answer that is only a think block raises `RuntimeError`
- [X] T014 [US2] In `src/api/schemas.py`, add `QuestionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]` and use it in `QuestionRequest` and `ConversationMessageRequest`
- [X] T015 [US2] Remove the manual blank checks and `.strip()` calls from `src/api/routes.py`
- [X] T016 [US2] Register an `OllamaUnavailableError` → 503 exception handler in `src/api/app.py`
- [X] T017 [US2] In `src/rag/generator.py`, split the citation rule out of `SYSTEM_PROMPT` into `CITATIONS_OFF_RULE` / `CITATIONS_ON_RULE`, choosing one per call

**Checkpoint**: US2 tests pass.

---

## Phase 5: User Story 3 - No redundant work per turn (P2)

**Goal**: One Qdrant client and one store per process; no post-write conversation reload; one client for bulk indexing.

**Independent Test**: `pytest tests/test_indexer.py tests/test_api.py tests/test_conversations.py`

- [X] T018 [P] [US3] Add tests to `tests/test_indexer.py`: `search_chunks()` without a client uses `get_shared_client()` and never closes it; two calls create the client once
- [X] T019 [P] [US3] Add a test to `tests/test_api.py`: a chat turn does not call `store.get_conversation` (spy), and the response still carries the conversation title/updated_at
- [X] T020 [US3] In `src/vector_db/qdrant_client.py`, add `get_shared_client()` (lazy, lock-guarded, cached), `close_shared_client()`, and a module `QUERY_LOCK` (research.md R2)
- [X] T021 [US3] In `src/vector_db/indexer.py` `search_chunks`, use the shared client when `client is None`, hold `QUERY_LOCK` during the query, and never close the shared client
- [X] T022 [US3] Add a FastAPI `lifespan` to `src/api/app.py` that calls `close_shared_client()` on shutdown
- [X] T023 [US3] Make `get_conversation_store()` in `src/api/routes.py` return one cached instance (`functools.cache`)
- [X] T024 [US3] Make `append_exchange` / `replace_exchange` in `src/conversations/store.py` return a `conversation` summary (data-model.md "Store write result"); routes use it instead of `get_conversation`
- [X] T025 [US3] Change `scripts/index_supported_documents.py` to open one `get_qdrant_client()` for all files, pass it to `index_file`, and close it in `finally`; convert the file to tab indentation

**Checkpoint**: US3 tests pass.

---

## Phase 6: User Story 4 - One definition per behavior (P3)

**Goal**: Shared helpers; typed context; title rules; consolidated scripts; OS-neutral names.

**Independent Test**: full suite, plus the title and path tests below

- [X] T026 [P] [US4] Add tests to `tests/test_conversations.py`: explicit title kept across first send and first-message edit; default "New chat" re-titled on send and edit; opening a DB that lacks the `title_is_auto` column migrates it (data-model.md Conversation.title_is_auto)
- [X] T027 [P] [US4] Add a test to `tests/test_retrieval.py`: the fallback title derives from both `a/b/file.pdf` and `a\b\file.pdf`
- [X] T028 [US4] In `src/conversations/store.py`: add the `title_is_auto` column (data-model.md Conversation.title_is_auto) with an `ALTER TABLE` migration; `create_conversation(title: str | None)`; `_make_title(question)` used by both write paths; re-title rules per data-model.md Conversation.title
- [X] T029 [US4] In `src/api/schemas.py`, make `CreateConversationRequest.title` optional (`str | None`, max 120) per contracts/api.md
- [X] T030 [US4] Replace the dict returned by `prepare_conversation_context` in `src/conversations/context.py` with a frozen `ConversationContext` dataclass (data-model.md ConversationContext); update `tests/test_conversations.py`
- [X] T031 [US4] Refactor `src/api/routes.py`: `_build_sources(passages)`, a single `NO_PASSAGES_ANSWER` constant, `_answer_turn(question, context, request)`, `_turn_response(result)`; send/edit/ask become thin
- [X] T032 [US4] Use `PureWindowsPath(source).name` for the fallback title in `src/rag/retriever.py`
- [X] T033 [P] [US4] Create `src/evaluation/topics.py` with `CLINICAL_TOPIC_AREAS` (the full list from `scripts/generate_case_report.py`)
- [X] T034 [US4] `scripts/generate_case_report.py`: `TOPIC_AREAS = CLINICAL_TOPIC_AREAS`; `_request_case` uses `ollama.chat(..., response_format="json", timeout=180)` + `ollama.parse_json_content`; update the patch targets in `tests/test_case_report.py`
- [X] T035 [US4] `scripts/run_guideline_evaluation.py`: `TOPIC_AREAS = CLINICAL_TOPIC_AREAS[:10]`; `_request_case` uses `ollama.chat` + `parse_json_content`

**Checkpoint**: full suite green.

---

## Phase 7: Polish

- [X] T036 Run the full suite (`.venv\Scripts\python -m pytest -q`) and confirm the passing count ≥ 53 + new tests
- [X] T037 Grep for leftovers: no `urlopen` outside `src/llm/ollama.py`, no `"New chat"` title logic outside store/schemas, no space-indented Python in `src/` or `scripts/`
- [X] T038 Confirm `git status` shows `src/rag/teb` untouched and update `README.md` with the re-index note from quickstart.md

---

## Dependencies & Execution Order

- Setup → Foundational (T002–T006) → US1, US2, US3, US4.
- US1 depends only on Foundational (parser/indexer files).
- US2 T017 depends on T005 (generator refactor).
- US3 T024 and US4 T028 both edit `store.py`: do T024 before T028.
- US2 T015, US3 T023/T024 and US4 T031 all edit `routes.py`: run in that order.
- Polish runs last.

## Parallel Examples

- US1: T007 ∥ T008 (different test files).
- US2: T012 ∥ T013.
- US3: T018 ∥ T019.
- US4: T026 ∥ T027 ∥ T033.

## Implementation Strategy

MVP = Foundational + US1 (the safety-critical ingestion fix). Then US2 (bug + error clarity),
US3 (performance), US4 (structure). Run the suite at every checkpoint.

## Phase 8: Convergence

- [X] T039 CRITICAL: Raise a dedicated `VectorIndexUnavailableError` from `get_shared_client()` in `src/vector_db/qdrant_client.py` when the local index cannot be opened (e.g. locked by another process), and map it to HTTP 503 with a readable message in `src/api/app.py`; add a test in `tests/test_api.py` per Constitution III (partial)
- [X] T040 Add a test in `tests/test_indexer.py` that `scripts/index_supported_documents.py` `main()` opens one Qdrant client for multiple files and closes it once per SC-004 (partial)
- [X] T041 Make XML extraction in `src/ingestion/parser.py` return no excerpt when the document has no `body` text (e.g. only a reference list); add a test in `tests/test_ingestion_formats.py` per spec Edge Cases (partial)
