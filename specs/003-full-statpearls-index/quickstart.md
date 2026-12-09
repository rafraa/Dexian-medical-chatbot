# Quickstart: Full StatPearls Reference Library

Stop the API server before indexing or benchmarking, because only one process can open a local Qdrant library at a time.

Every GPU step below is announced before it starts.

## 1. Download and extract (no GPU)

```powershell
# The archive is downloaded to data/raw_documents/statpearls-full/statpearls_NBK430685.tar.gz
.venv\Scripts\python scripts/extract_statpearls.py data/raw_documents/statpearls-full/statpearls_NBK430685.tar.gz data/raw_documents/statpearls-full/nxml
```

Expected: about 9,000 chapter files.

## 2. Timed sample (GPU, a few minutes)

```powershell
.venv\Scripts\python scripts/index_supported_documents.py data/raw_documents/statpearls-full/nxml --jurisdiction US --sample 50
```

Expected: the sample duration and an estimate for the full build.

## 3. Full build (GPU, as estimated; needs the user's go-ahead)

```powershell
$env:QDRANT_PATH = "qdrant_data_full"
.venv\Scripts\python scripts/index_supported_documents.py data/raw_documents/statpearls-full/nxml --jurisdiction US --fresh --resume
```

If the run is interrupted, re-run the same command; `--resume` continues where it stopped.

## 4. Spot-check (seconds)

Search both libraries for "Lemierre syndrome septic thrombophlebitis internal jugular vein".

Expected: the new library returns the Lemierre chapter in its top 5.

## 5. Benchmark before and after (GPU, about 70 minutes each)

```powershell
$env:QDRANT_PATH = "qdrant_data";      .venv\Scripts\python scripts/run_clinical_benchmark.py --pipeline clinical
$env:QDRANT_PATH = "qdrant_data_full"; .venv\Scripts\python scripts/run_clinical_benchmark.py --pipeline clinical
```

Record both runs in `specs/003-full-statpearls-index/benchmark.md` with the per-category safety gate.

## 6. Switch or roll back

Set `QDRANT_PATH=qdrant_data_full` in `.env` to use the new library. Remove it to return to the old one.

Rollback check: the old library still has 21,144 chunks and 747 sources.
