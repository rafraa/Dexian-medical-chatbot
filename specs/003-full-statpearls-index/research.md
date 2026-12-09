# Research: Full StatPearls Reference Library

## R1 Duplicates and rollback: build a separate library

- **Decision**: build `qdrant_data_full` from the archive alone. Leave `qdrant_data` untouched, and switch libraries with `QDRANT_PATH`.
- **Rationale**:
  - The archive is the newer superset of the 747 chapters, so building from it alone satisfies FR-004: each chapter appears once, and the newest version wins.
  - No per-chapter matching between old and new libraries is needed.
  - The untouched folder is the backup (FR-002) and the rollback (FR-003, SC-006: still 21,144 chunks and 747 sources).
  - The before/after benchmark can switch libraries with one environment variable.
- **Alternatives considered**:
  - **Add to the existing collection, removing old copies by file name**: needs fragile path matching, mutates the only working library, and rollback means restoring a copy.
  - **Copy `qdrant_data`, then add to the copy**: duplicates chapters, because sources are stored by full path.

## R2 Per-file delete cost in local Qdrant

- **Decision**: add `replace_existing: bool = True` to `index_file`. The script passes `False` in `--fresh` mode.
- **Rationale**: local-mode filtered delete is a full scan, which makes the build O(files × points). A fresh collection has nothing to replace. The deterministic uuid5 point IDs keep re-runs idempotent.
- **Alternative considered**: a payload index on `source`. Local mode does not use payload indexes for filtering, so it would not help.

## R3 Resume

- **Decision**: a manifest, `qdrant_data_full/index-manifest.jsonl`, with one line per finished file (`{"file", "chunks", "seconds"}`), appended after each successful upsert. `--resume` skips files already listed.
- **Rationale**: cheap, survives crashes, and needs no collection scan. If a crash happens after the upsert but before the manifest line is written, re-indexing that one file is harmless because the point IDs are deterministic.

## R4 Timed sample and ETA

- **Decision**: `--sample N` indexes the first N files (default 50) into a throwaway folder, then reports chunks per file, seconds per file, and the estimated total (seconds per file × total files). The full run prints `[done/total] file chunks | elapsed | ETA` per file, with the ETA taken from the running average.
- **Rationale**: StatPearls chapters vary in length, so seconds per file averaged over 50+ files is a fair estimate (SC-007 allows ±30%).

## R5 Safe extraction

- **Decision**: stream the archive with stdlib `tarfile` and write only regular `*.nxml` members whose paths are relative and contain no `..`, under their base name only (flattened). Links and other member types are never written. This is at least as strict as `filter="data"`, and the flattening needs this approach anyway. Report the total count.
- **Rationale**: the archive is untrusted input, and the images and other files in it are not used.

## R6 Before/after measurement

- **Decision**: run `scripts/run_clinical_benchmark.py --pipeline clinical` twice with the current code (002 iteration 2):
  - with `QDRANT_PATH=qdrant_data` (before)
  - with `QDRANT_PATH=qdrant_data_full` (after)
- **Rationale**: constitution VII wants identical code and settings, so the library is the only difference. The "before" run also gives 002's T035 its iteration-2 numbers.

## R7 Lemierre spot-check

- **Decision**: a small script call to `search_chunks("Lemierre syndrome septic thrombophlebitis internal jugular vein", limit=5)` against each library. Record the top-5 titles.

## R8 Cross-file embedding batches (added after the T013 sample)

- **Decision**: `index_files(paths, ...)` parses a group of files (6 per group in the script) and embeds all their chunks in one `embed_texts` call, then upserts each file. `EMBEDDING_BATCH_SIZE` is now a setting, defaulting to 128 (it was a hard-coded 32). `index_file` calls `index_files` with one path, so there is still a single indexing code path (constitution V). A failed group is retried file by file, so one bad chapter only fails itself.
- **Rationale**: a chapter is ~23 chunks, so one call per file never filled a batch. Measured on the 50-chapter sample: 3.15 s per chapter before, 1.20 s after (8 h 27 min → 3 h 13 min for the full build). A batch of 384 crashed the Ollama embedding runner, so 128 keeps a wide margin.
