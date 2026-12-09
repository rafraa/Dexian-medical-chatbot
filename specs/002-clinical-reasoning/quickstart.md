# Quickstart: Clinical Reasoning Pipeline

## Prerequisites
- Ollama is running with `qwen3:8b` and `bge-m3`. The index is built (21,144 chunks). The API server is stopped while you benchmark, because the local index allows one process at a time.

## 1. Unit tests
```
.venv\Scripts\python -m pytest -q
```
Expected: all tests pass (77 before this feature, plus the new ones).

## 2. Baseline (before the pipeline is wired in)
```
.venv\Scripts\python scripts\run_clinical_benchmark.py --pipeline baseline
```
Copy the aggregate table into `specs/002-clinical-reasoning/benchmark.md` under "Baseline".

## 3. After the change
```
.venv\Scripts\python scripts\run_clinical_benchmark.py --pipeline clinical
```
Compare against the baseline using the success criteria:

| ID | Target |
|---|---|
| SC-001 | Asks on at least 80% of incomplete cases, and unnecessarily on at most 20% of complete ones |
| SC-002 | Rare-case top-3 diagnosis rate at least 25 points above baseline |
| SC-003 | Plan score at least 30 points above baseline |
| SC-004 | Unsupported claims and missed red flags not worse than baseline in any category (safety gate) |
| SC-005 | Maximum run of consecutive question turns is 2 or fewer |
| SC-006 | Answer turn under 60 s; question turn under 20 s |

## 4. Manual check (web UI, server running)
- **"I have chest pain"**: expect 1–3 questions and no diagnosis.
- **"crushing chest pain and sweating for 20 minutes"**: expect the reply to open with urgent advice.
- **Unhelpful replies:** keep answering "not sure". By the third assistant turn, expect an answer with stated assumptions.
- **A clinician-style case:** expect a ranked differential and all plan sections, with uncovered ones marked "Not covered by the available references".

## 5. Model experiments
Set `INTAKE_MODEL=qwen3:4b` (or `REASONING_MODEL=qwen3:14b`, `ANSWER_MODEL=medgemma:4b`) in `.env`, then rerun step 3. Different models per step mean Ollama swaps models within a turn, so expect slower turns.
