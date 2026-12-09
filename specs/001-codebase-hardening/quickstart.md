# Quickstart: Validating Codebase Hardening

## Prerequisites

- Project venv: `.venv\Scripts\python`
- No Ollama or Qdrant data needed for automated validation.

## Automated validation

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass, including the new regression tests for:

- NXML order and ref-list skipping (`tests/test_ingestion_formats.py`)
- Blank question → 422 on every question endpoint, nothing stored (`tests/test_api.py`)
- Ollama unreachable → 503 (`tests/test_api.py`)
- Shared Qdrant client reused, not closed by searches (`tests/test_indexer.py`)
- Stale chunks deleted on re-index (`tests/test_indexer.py`)
- Explicit titles kept across first-message edits; migration of old DBs (`tests/test_conversations.py`)
- `<think>` stripped; no contradictory citation rule (`tests/test_generation.py`)
- Display name from `/` and `\` paths (`tests/test_retrieval.py`)

## Manual validation (optional; uses GPU via Ollama)

1. Start Ollama and the API: `.venv\Scripts\python -m uvicorn src.api.app:app`.
2. Ask several questions; responses work and the server log shows no repeated index loads.
3. Stop Ollama and ask again: expect HTTP 503 with a readable message.

## After merging

Re-index XML/NXML sources so stored chunks get the corrected reading order. Stop the API server
first, because local Qdrant allows one process at a time:

```powershell
.venv\Scripts\python scripts\index_supported_documents.py "<folder>" --jurisdiction <EG|EU|US>
```
