# Data Model: Full StatPearls Reference Library

## Library

A local Qdrant folder plus collection `dmd_medical_guidelines`.

| Field | Constraint |
|---|---|
| `path` | `qdrant_data` (before and rollback; never written by this feature) or `qdrant_data_full` (new) |
| `chunk_count` | `qdrant_data` stays at 21,144 |
| `source_count` | `qdrant_data` stays at 747 |

## Chunk (point)

The payload is unchanged from today: `text`, `source`, `page`, `chunk_index`, `jurisdiction`, and the parser metadata (`title`, `publisher`, `license`, …).

| Field | Constraint |
|---|---|
| `id` | uuid5(`source:page:chunk_index`), so it is deterministic and a re-run overwrites the same point |

## ManifestEntry

One JSON line per indexed file, in `<library>/index-manifest.jsonl`:

| Field | Type | Constraint |
|---|---|---|
| `file` | str | file name, unique within a manifest |
| `chunks` | int | ≥ 0 (0 means no readable text; the file counts as skipped in the report) |
| `seconds` | float | ≥ 0 |

## SampleEstimate

The output of `--sample`:

| Field | Type |
|---|---|
| `files` | int (N) |
| `chunks` | int |
| `seconds` | float |
| `seconds_per_file` | float |
| `total_files` | int |
| `estimated_total_seconds` | float = seconds_per_file × total_files |

## IndexingRunReport

Printed at the end of a run:

| Field | Meaning |
|---|---|
| `found` | chapter files found |
| `indexed` | files that produced chunks |
| `skipped_empty` | files with no readable text |
| `failed` | files that raised, each listed with its error |
| `resumed_skipped` | files skipped because the manifest already listed them |
| `total_chunks` | chunks written |
| `seconds` | run duration |
