# CLI Contract: `scripts/run_clinical_benchmark.py`

```
python scripts/run_clinical_benchmark.py [--pipeline clinical|baseline]
    [--cases evaluation/cases/clinical-v1.json] [--only ID[,ID...]] [--output DIR]
```

- Default `--pipeline clinical`. `baseline` runs today's single-step behaviour.
- Writes `evaluation/reports/clinical-<pipeline>-<timestamp>.md` and `.json`, and prints the aggregate table.
- Exit code 0 when all cases ran. Non-zero if the case file is invalid or Ollama is unreachable.
- Per-step models come from the settings (`INTAKE_MODEL`, `REASONING_MODEL`, `ANSWER_MODEL`, `JUDGE_MODEL`) and are recorded in the report.
