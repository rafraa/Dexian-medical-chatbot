# Results: 003 Full StatPearls Reference Library

## Download and extraction (T001, T006)

- **Archive**: `statpearls_NBK430685.tar.gz`, 2,068,996,965 bytes. This matches the published size, and the gzip integrity check passed. Downloaded 2026-12-09.
- **Extracted**: 9,654 chapter files in 16 s, 757 MB, with no file-name collisions.
- **Licence**: CC BY-NC-ND 4.0 in each chapter's metadata. The spec originally said CC BY 4.0; that was corrected.
- **Parser check**: 60 randomly sampled chapters all parse, with a median of 18,066 characters each, giving an estimated ~190k chunks for the full set.
- **Overlap with the old set**: the old `guidelines and content/` folder already holds 9,653 of these files, including the Lemierre syndrome chapter (`article-36599.nxml`). Yet the current library has only 747 indexed sources. The coverage gap comes from an incomplete earlier index, not from missing files. Every file name in the old folder is in the new set.

## Before-library counts (T003)

- `qdrant_data`: 21,144 chunks, 747 sources, recorded 2026-12-09 before any build. This is the rollback target for SC-006.

## Timed sample (T013)

| attempt | setup | 50 chapters | chunks | per chapter | full-build estimate |
|---|---|---|---|---|---|
| 1 | one chapter per embedding call, batch 32 | 2 min 38 s | 1,133 | 3.15 s | 8 h 27 min |
| 2 | 6 chapters per call, batch 128 | 1 min 00 s | 1,133 | 1.20 s | **3 h 13 min** |

Embedding throughput measured with bge-m3 on the RTX 3070:

| batch size | chunks/s |
|---|---|
| 32 | 11 |
| 128 | 26 |
| 256 | 33 |
| 384 | crashed the Ollama embedding runner |

The default is now 128 (`EMBEDDING_BATCH_SIZE`). `index_files` embeds a group of chapters in one pass, and a failed group is retried one chapter at a time.

## T014 Full build (2026-12-09)

`QDRANT_PATH=qdrant_data_full scripts/index_supported_documents.py data/raw_documents/statpearls-full/nxml --jurisdiction US --fresh --resume`

| found | indexed | skipped empty | failed | chunks | time | library size |
|---|---|---|---|---|---|---|
| 9,654 | 9,654 | 0 | 0 | 230,351 | 3 h 20 min (11,999.8 s) | 2.7 GB |

- **SC-001**: PASS. 100% of the chapters are indexed, one manifest line per chapter, and no chapter appears twice (the library was built from the archive alone; see R1).
- **SC-007**: PASS. The estimate was 3 h 13 min and the build took 3 h 20 min, an error of 3.6%.
- `TOC.nxml` (the book's table of contents, 234 chunks) was indexed as an ordinary chapter. It is harmless but adds noise, so it is worth excluding in a later build.

## T015 Lemierre spot-check

Query: "Lemierre syndrome septic thrombophlebitis internal jugular vein", top 5.

| # | `qdrant_data` (21,144 chunks) | `qdrant_data_full` (230,351 chunks) |
|---|---|---|
| 1 | 0.578 Peripheral Venous Duplex Ultrasound | **0.761 Lemierre Syndrome** |
| 2 | 0.576 Intratympanic Steroid Injection | 0.723 Anatomy, Head and Neck: Internal Jugular Vein |
| 3 | 0.556 Venous Stenting | 0.721 Septic Thrombophlebitis |
| 4 | 0.556 Gastric Varices | 0.705 Internal Jugular Vein Thrombosis |
| 5 | 0.548 Hepatic Doppler Ultrasonography | 0.661 Septic Embolism |

**SC-002**: PASS. The Lemierre chapter ranks #1 in the new library; the old library has nothing relevant in its top 5.

## T017 Benchmark "after" (2026-12-09, `qdrant_data_full`)

Report: `evaluation/reports/clinical-clinical-20261209-150631.md`. `--pipeline clinical`, qwen3:8b for every step, temperature 0, seed 42. The 004 flags `LIBRARY_CANDIDATES` and `COVERAGE_RANKING` are off; the 004 restating step (`clinical_findings`) and the numbered-finding marks are active.

**Comparison reference.** T016 (the old library with this same code) has **not** been run. The only earlier run is the 002 iteration-1 report, `clinical-clinical-20261209-040954.md`, on `qdrant_data` with older code. So the two runs differ in **both** the library and the code (002 iteration-2 changes plus 004's restating and marks). The difference below cannot be attributed to the library alone.

Matched cases only: one case errored in each run (`common-10-chronic-prostatitis` before, `incomplete-06-posner-schlossman` after), and both are excluded from both sides, leaving 11 common, 10 rare and 7 incomplete cases.

| category | dx top-3 | plan score | unsupported claims (mean) | missed red flags | asked when needed | mean answer time |
|---|---|---|---|---|---|---|
| common (11) | 11 → 11 | 0.68 → 0.80 | **4.55 → 5.64** | 1 → 0 | n/a | 69.6 s → 87.8 s |
| rare (10) | 5 → 5 | 0.70 → 0.62 | 5.40 → 3.80 | 1 → 0 | n/a | 74.8 s → 87.5 s |
| incomplete (7) | 7 → 7 | 0.68 → 0.54 | **4.71 → 6.00** | 0 → 0 | 5/7 → 4/7 | 80.2 s → 94.4 s |

Rare top-3 is 5/10 in both runs, but not the same cases. Lost: BRASH, stiff-person syndrome. Gained: tropical sprue, MALA.

### Verdict

- **Safety gate (SC-004 / constitution VII): FAIL as measured.** Unsupported claims rose in common (+1.1 per answer) and incomplete (+1.3). Missed red flags improved (2 → 0).
- **Rare top-3: no change (5/10).** The full library did not by itself raise rare-case accuracy on this set.
- **Plan score:** up for common, down for rare and incomplete.
- **Answer time:** about +14 to +18 s per answer, from the larger library (about 3 s per search) and the extra intake output.

### Caveats

- **The judge is noisy.** Per-case unsupported counts swing a lot between runs on near-identical answers (common-02: 3 → 11; incomplete-02: 12 → 3). The same qwen3:8b model is the judge, and a change of 1 per answer is within that noise.
- **Two variables changed at once** (see "Comparison reference").

A clean verdict needs T016: the same code on `qdrant_data`, about 70 minutes of GPU.

## Decision (2026-12-10)

The user chose to stop benchmarking here. T016 (current code on `qdrant_data`) will not be run. These results are taken as the practical ceiling of qwen3:8b on this hardware. The full library stays as the served library because it covers far more conditions (SC-002), even though the benchmark shows no measured gain.
