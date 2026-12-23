# Benchmark results

Two full runs of the clinical benchmark (`evaluation/cases/clinical-v1.json`, 30 cases)
are published here with every transcript. They were made with `qwen3:8b` for every
step (intake, reasoning, answer, judge), temperature 0, seed 42 and an 8192-token
context, on one RTX 3070 (8 GB).

| Report | Pipeline | Library |
|---|---|---|
| [clinical-clinical-20261209-150631.md](clinical-clinical-20261209-150631.md) | multi-step clinical pipeline (current) | full StatPearls: 9,654 chapters, 230,351 chunks |
| [clinical-baseline-20261208-152426.md](clinical-baseline-20261208-152426.md) | single-step RAG baseline | 747 chapters, 21,144 chunks |

## Current pipeline

One case (`incomplete-06-posner-schlossman`) hit the Ollama timeout and is excluded.

| group | cases | dx top-3 | plan score | unsupported claims / answer | missed red flags | asked when needed | longest question run | median answer time |
|---|---|---|---|---|---|---|---|---|
| common | 12 | 1.00 | 0.75 | 5.50 | 0 | n/a | 2 | 78 s |
| rare | 10 | 0.50 | 0.62 | 3.80 | 0 | n/a | 2 | 82 s |
| incomplete | 7 | 1.00 | 0.54 | 6.00 | 0 | 0.57 | 2 | 73 s |
| **overall** | **29** | **0.83** | **0.66** | **5.03** | **0** | **0.57** | **2** | **79 s** |

## Against the single-step baseline

| metric (overall) | baseline (30 cases) | clinical pipeline (29 cases) |
|---|---|---|
| diagnosis in top 3 | 0.83 | 0.83 |
| missed red flags | 1 | 0 |
| longest run of question turns | 6 | 2 |
| asks a question when the case is incomplete (higher is better) | 0.62 | 0.57 |
| asks a question when the case is complete (lower is better) | 0.95 | 0.77 |
| unsupported claims per answer | 4.57 | 5.03 |
| median answer time | 22 s | 79 s |

The pipeline asks fewer unneeded questions, stops asking sooner and missed no red
flags. It asks slightly less often when details really are missing, does not yet beat
the baseline on unsupported claims, and its answers take about four times longer. The two runs also used different indexes, so these differences cannot be
attributed to the pipeline alone.

## How to read these numbers

- **The cases are not clinician-reviewed.** Treat the scores as comparisons between
  runs, not as clinical accuracy.
- **The judge is noisy.** Unsupported claims are counted by the same 8B model. On
  near-identical answers the per-case count can swing from 3 to 11, so a change of
  about 1 per answer is within the noise.
- **Diagnosis matching is by phrase.** A clinically right answer worded differently
  from the case's term list scores as a miss until the list gains that wording.

The full analysis, including the success criteria the pipeline did not meet, is in
[specs/002-clinical-reasoning/benchmark.md](../../specs/002-clinical-reasoning/benchmark.md)
and [specs/003-full-statpearls-index/benchmark.md](../../specs/003-full-statpearls-index/benchmark.md).
