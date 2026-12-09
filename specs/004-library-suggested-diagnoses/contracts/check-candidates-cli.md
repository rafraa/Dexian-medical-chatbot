# Contract: `scripts/check_candidates.py`

```text
python scripts/check_candidates.py [--cases evaluation/cases/manual-rare.json] [--live] [--limit 5]
```

| Option | Meaning |
|---|---|
| `--cases` | The case file (data-model.md, "Manual rare cases"). |
| `--live` | Runs the real intake step on each case's `text` and uses its `clinical_findings` instead of the stored ones. This uses the chat model on the GPU, under a minute in total. |
| `--limit` | The number of library candidates per case (default 5). |

The library is taken from `QDRANT_PATH`, and the server must be stopped first (single-process lock).

## Output

One block per case, then a summary line:

```text
== lemierre  (findings: stored)
  1. 0.761 Lemierre Syndrome          <- expected
  2. 0.721 Septic Thrombophlebitis
  ...
  HIT
Summary: 2/2 cases hit (SC-001 PASS)
```

The exit code is 0 when every case hits and 1 otherwise.
