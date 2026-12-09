# Research: Codebase Hardening

## R1. Order-preserving NXML extraction

- **Decision**: Recursive walk emitting `text`, then each child, then the child's `tail`. A known
  set of inline JATS tags (`italic`, `bold`, `sup`, `sub`, `xref`, `underline`, `sc`, `monospace`,
  `ext-link`, `named-content`, `styled-content`, `inline-formula`, `uri`, `email`, `abbrev`) join
  without a break; every other element is a block boundary. `ref-list` subtrees are skipped.
- **Rationale**: Keeps sentences whole while preserving today's separation of metadata fields
  (e.g. `surname`/`given-names` stay separate). Skipping only `ref-list` removes bibliography noise
  without dropping appendices or acknowledgements.
- **Alternatives**: `"".join(root.itertext())` (merges adjacent metadata words, e.g. "SmithJ");
  dropping all `<back>` (loses appendices).

## R2. Qdrant client lifecycle

- **Decision**: `get_shared_client()` (lazily created, cached per process, guarded by a lock for
  creation and for queries), `close_shared_client()` called from FastAPI lifespan shutdown.
  `search_chunks(client=None)` uses the shared client and never closes it. `get_qdrant_client()`
  remains for scripts that own a short-lived client.
- **Rationale**: Local mode loads the whole collection into memory on open and holds a folder lock;
  one instance per process removes reload cost and lock collisions. A lock serializes access
  because the local client is not documented as thread-safe and FastAPI runs sync handlers in a
  thread pool.
- **Alternatives**: Qdrant server mode (new service, violates local simplicity); FastAPI
  `Depends` with app state (breaks existing monkeypatch-based tests for little gain).

## R3. Conversation store reuse

- **Decision**: `routes.get_conversation_store()` decorated with `functools.cache`; SQLite
  connections remain per operation.
- **Rationale**: Removes per-request schema DDL; per-operation connections are cheap and avoid
  cross-thread sqlite3 connection issues. Tests already monkeypatch this function.

## R4. Ollama client consolidation and outage handling

- **Decision**: `src/llm/ollama.py` exposes `chat(messages, *, response_format=None,
  timeout=120)`, `embed(texts, timeout=120)`, and `parse_json_content(content)`. Connection
  failures (`URLError` that is not `HTTPError`, `TimeoutError`, `ConnectionError`) raise
  `OllamaUnavailableError`; HTTP errors raise `RuntimeError` with status and body excerpt.
  An app exception handler maps `OllamaUnavailableError` to 503.
- **Rationale**: One place for headers, keep-alive, timeouts, and response validation.

## R5. Thinking-block leakage (qwen3)

- **Decision**: Strip `<think>…</think>` (DOTALL, case-insensitive) from chat content before
  validation; do not send the `think` request flag.
- **Rationale**: Works across Ollama versions; sending `think` to a model or server that doesn't
  support it can error. An answer empty after stripping is rejected as invalid.

## R6. Stale chunks on re-index

- **Decision**: Parse, chunk and embed first; then delete all points whose `source` equals the
  file's source string; then upsert. If the file yields zero chunks, still delete its old points.
- **Rationale**: Deleting after a successful embed avoids losing the old chunks when Ollama fails
  mid-run.

## R7. Chat titles

- **Decision**: Add `title_is_auto INTEGER NOT NULL DEFAULT 1` to `conversations`, added with
  `ALTER TABLE` when missing. A chat created with no title, blank, or "New chat" is automatic. The
  first exchange re-titles automatic chats; editing the first user message re-titles automatic
  chats only. One `_make_title()` helper.
- **Rationale**: Matches the clarified spec; existing rows default to automatic (today's behavior).

## R8. Platform-neutral display names

- **Decision**: `PureWindowsPath(source).name`, which splits on both `\` and `/`.
- **Rationale**: Works for paths indexed on either OS without rewriting stored data.

## Deferred

- Retrieval query redesign (LLM query rewriting / multi-query merge): out of scope.
