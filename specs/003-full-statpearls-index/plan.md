# Implementation Plan: Full StatPearls Reference Library

**Branch**: `003-full-statpearls-index` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-full-statpearls-index/spec.md`

## Summary

The full StatPearls collection (about 9,000 chapters, from NCBI's bulk archive) gets its own Qdrant folder, `qdrant_data_full`, built only from the archive.

- **Before library and rollback**: `qdrant_data` (747 chapters, 21,144 chunks) is never written to, so it is both the "before" library and the rollback. Switching between libraries means setting `QDRANT_PATH`.
- **Indexing script**: `scripts/index_supported_documents.py` gains:
  - a fresh-build mode that skips the per-file delete scan
  - a resume manifest
  - a timed sample with an ETA
  - per-file progress output
- **Archive extraction**: a small, safe extraction step pulls only the `.nxml` chapters out of the archive.
- **Measurement**: quality is measured with the existing clinical benchmark (002), run once per library with identical code and settings.

## Technical Context

**Language/Version**: Python 3.11 (tabs)

**Primary Dependencies**: existing only: qdrant-client (local mode), Ollama `bge-m3` embeddings, and the stdlib `tarfile`, `json` and `time`. No new runtime dependencies.

**Storage**: a new local Qdrant folder `qdrant_data_full/`, which is git-ignored by the existing `qdrant_data*` patterns. A run manifest sits inside it. The archive and extracted chapters go under `data/raw_documents/statpearls-full/`, which is git-ignored.

**Testing**: pytest. The new logic (manifest, fresh mode, progress and ETA, extraction filter) is tested with a fake client and fake embedder, and with no Ollama or real Qdrant (constitution VI).

**Target Platform**: Windows 11 laptop, RTX 3070 (8 GB), 16 GB RAM.

**Project Type**: local web service plus CLI scripts.

**Performance Goals**: the full build finishes within the time estimated by the timed sample (±30%, SC-007). The per-file cost must not grow with collection size.

**Constraints**: the GPU is shared with the user's games, so the user gives a go-ahead before the full build (FR-008). The API server must be stopped during the build, because local Qdrant allows one process at a time. Memory: about 250k × 1024 float32 vectors is roughly 1 GB, plus payloads, all within 16 GB.

**Scale/Scope**: about 9,000 chapters and about 200k–300k chunks; there are about 10× the current size.

## Constitution Check

| Principle | Status |
|---|---|
| I. Source-grounded safety | ✅ Text extraction and chunking are unchanged. The new chapters only add evidence. |
| II. Local-first | ⚠️ A one-time download from NCBI. This is a developer tooling step, not an application call; see Complexity Tracking. Runtime stays fully local. |
| III. Validate at boundary | n/a (no API change) |
| IV. Resource lifecycle | ✅ One shared Qdrant client for the whole run. Each file is parsed once. ⚠️ Fresh mode skips "delete previous chunks", which is justified below. |
| V. Single source of truth | ✅ Extends the existing `index_file` and indexing script; no parallel indexer. |
| VI. Tests | ✅ New unit tests for each new behaviour; the full suite stays green. |
| VII. Measured quality | ✅ The 002 clinical benchmark runs before (on `qdrant_data`) and after (on `qdrant_data_full`) with identical code. Results go to `specs/003-full-statpearls-index/benchmark.md`. Safety gate per category. |
| `src/rag/teb` protected | ✅ Not touched. |

Re-check after design: unchanged (passes, with the two justified deviations).

## Project Structure

### Documentation (this feature)

```text
specs/003-full-statpearls-index/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/cli.md
├── benchmark.md          # created during implement
├── checklists/requirements.md
└── tasks.md              # /speckit-tasks
```

### Source Code (repository root)

```text
scripts/
├── extract_statpearls.py          # NEW: safe .nxml-only extraction plus counts
└── index_supported_documents.py   # CHANGED: --fresh, --resume manifest, --sample timing, progress
src/vector_db/
└── indexer.py                     # CHANGED: index_file(..., replace_existing=True)
tests/
├── test_indexer.py                # CHANGED: replace_existing=False skips the delete
├── test_index_script.py           # NEW: manifest, resume, progress and ETA, sample estimate
└── test_extract_statpearls.py     # NEW: only .nxml extracted; path traversal refused
```

**Structure Decision**: extend the existing indexing script and `index_file` instead of adding a new indexer (constitution V). Extraction is a separate script because it runs once per archive.

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|---|---|---|
| Network download from NCBI (II) | The library cannot be expanded without fetching the archive. | Manual download by the user. That is the same network access with more friction, and the app itself still makes no external calls. |
| Fresh mode skips the per-file delete (IV) | In local mode, `delete` by filter scans every stored point. At ~250k points over ~9,000 files that is about 10⁹ payload checks, making the build quadratic. | Keeping the delete. In fresh mode the collection is new, so no stale chunks can exist. Point IDs are deterministic (uuid5 of source:page:chunk), so re-running a file overwrites the same points. Normal (non-fresh) indexing keeps the delete. |
