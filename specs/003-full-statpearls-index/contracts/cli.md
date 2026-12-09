# CLI Contract

## `scripts/extract_statpearls.py ARCHIVE DEST`

Extracts only the `*.nxml` members of `ARCHIVE` into `DEST`, flattened to file names. Only regular files with relative paths and no `..` are written; links and unsafe members are skipped.

Prints `Extracted N chapter files to DEST.` Exit code 0 on success.

## `scripts/index_supported_documents.py FOLDER --jurisdiction US [options]`

| Option | Meaning |
|---|---|
| `--limit N` | existing: only the first N files |
| `--fresh` | NEW: the target library is new; skip the per-file delete of previous chunks |
| `--resume` | NEW: skip files already in the target library's `index-manifest.jsonl` |
| `--sample N` | NEW: index the first N files into a temporary library, print a SampleEstimate for all files in FOLDER, then delete the temporary library |

**Target library**: `QDRANT_PATH` (default `qdrant_data`).

**Per-file output**: `[i/total] name: C chunks | elapsed HH:MM:SS | ETA HH:MM:SS`

**End of run**: the IndexingRunReport (see data-model.md).
