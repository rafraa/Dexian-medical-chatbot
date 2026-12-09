# Quickstart: Validating Library-Suggested Diagnoses

## Prerequisites

- The full library is built (feature 003): `qdrant_data_full/`.
- Ollama is running with `qwen3:8b` and `bge-m3`.
- **The API server is stopped** before any script below: the library can be opened by only one process.

## 1. Unit tests (no GPU)

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass, including `tests/test_candidates.py` and the new differential, intake and pipeline tests.

## 2. SC-001 offline candidate check (seconds of embedding)

```powershell
$env:QDRANT_PATH = "qdrant_data_full"
.venv\Scripts\python scripts\check_candidates.py
```

Expected: both cases are HIT, and the exit code is 0. The CLI is described in [contracts/check-candidates-cli.md](contracts/check-candidates-cli.md).

Optional end-to-end restating, about 1 minute of GPU (announce it first): add `--live`.

## 3. Benchmarks (GPU, about 70 min each; ask the user first)

```powershell
$env:QDRANT_PATH = "qdrant_data_full"
.venv\Scripts\python scripts\run_clinical_benchmark.py --pipeline clinical
```

- **Before**: run with the code before this feature, or reuse 003's T017 report.
- **After**: run with this feature.

Compare in `benchmark.md`:
- top-3 per category (SC-002, SC-003)
- candidate recall
- the safety gate (SC-004)
- mean answer time (SC-005)

## 4. Manual check

Start the server on the full library, then paste the porphyria case. Expected: acute intermittent porphyria is in the likely diagnoses, and the plan mentions urine porphobilinogen and hemin if the passages cover them.
