# Benchmark results: 002 Clinical Reasoning

Case set: `evaluation/cases/clinical-v1.json`, 30 cases (12 common, 10 rare, 8 incomplete). The cases were drafted without clinician review.

Sampling: temperature 0, seed 42. Judge: `qwen3:8b`. Hardware: RTX 3070 laptop GPU (8 GB), 16 GB RAM. The GPU was otherwise idle during both runs.

## Baseline (single-step pipeline, before this feature)

- Run: 2026-12-08T10:47:25+02:00
- Report: `evaluation/reports/clinical-baseline-20261208-104725.md` and `.json`
- Models: answer `qwen3:8b`
- Errors: none

| group | cases | asked_when_needed | asked_unnecessarily | dx_top3 | plan_score | unsupported_claims_mean | red_flags_missed | max_question_run | median_answer_s | median_question_s |
|---|---|---|---|---|---|---|---|---|---|---|
| common | 12 | — | 0.83 | 0.92 | 0.50 | 3.08 | 0 | 6 | 16.3 | 13.4 |
| rare | 10 | — | 0.80 | 0.70 | 0.72 | 5.40 | 3 | 6 | 18.2 | 17.5 |
| incomplete | 8 | 0.38 | — | 0.62 | 0.49 | 3.38 | 0 | 6 | 13.2 | 15.1 |
| overall | 30 | 0.38 | 0.82 | 0.77 | 0.57 | 3.93 | 3 | 6 | 15.8 | 15.1 |

### Notes on the baseline

- **Question metrics.** The single-step bot ends most answers with an offer such as "Would you like more details?". The spec's definition (FR-017) counts any reply ending in "?" without a plan heading as a question turn. That inflates `asked_unnecessarily` (0.82) and `max_question_run`, and it means `asked_when_needed` (0.38) is not real targeted questioning. Read the incomplete-case transcripts in the report for the qualitative picture.
- **max_question_run = 6** comes from the simulated patient's 2-reply cap being applied twice per case (once after the opening message and once after the final request), on top of the follow-ups.
- **Missed red flags** were all in rare cases: VKH, MALA and cortical venous thrombosis (one each). These numbers feed the SC-004 safety gate.
- **Unsupported claims** were highest on rare cases (5.4 per answer; Kleine-Levin 13, BRASH 10). This fits the excerpts not covering the condition, with the model filling the gap.

## Baseline (rescored) — T040

The original baseline above was scored with the old judge prompt and Ollama's default 4096-token context, which truncated prompts. This re-run uses the FR-023-aligned judge (T039) and `OLLAMA_NUM_CTX=8192`, the same settings as the clinical run. **This is the baseline the success criteria are compared against.**

- Run: 2026-12-08T15:24:26+02:00
- Report: `evaluation/reports/clinical-baseline-20261208-152426.md` and `.json`
- Models: answer `qwen3:8b`; judge `qwen3:8b`
- Errors: none

| group | cases | asked_when_needed | asked_unnecessarily | dx_top3 | plan_score | unsupported_claims_mean | red_flags_missed | max_question_run | median_answer_s | median_question_s |
|---|---|---|---|---|---|---|---|---|---|---|
| common | 12 | — | 0.92 | 0.92 | 0.63 | 4.67 | 0 | 6 | 17.8 | 21.1 |
| rare | 10 | — | 1.00 | 0.80 | 0.67 | 5.10 | 1 | 6 | 26.5 | 23.7 |
| incomplete | 8 | 0.62 | — | 0.75 | 0.59 | 3.75 | 0 | 6 | 19.7 | 21.3 |
| overall | 30 | 0.62 | 0.95 | 0.83 | 0.63 | 4.57 | 1 | 6 | 21.5 | 21.7 |

The larger context alone improved the baseline: rare top-3 went from 0.70 to 0.80, and missed red flags fell from 3 to 1 (VKH).

## After (clinical pipeline) — T034, run 1

- Run: 2026-12-08T16:25:22+02:00
- Report: `evaluation/reports/clinical-clinical-20261208-162522.md` and `.json`
- Models: intake, reasoning, answer and judge all `qwen3:8b`
- Errors: none. The judge output was unusable for one common case (bacterial keratitis), so common claims are averaged over 11 cases.

| group | cases | asked_when_needed | asked_unnecessarily | dx_top3 | plan_score | unsupported_claims_mean | red_flags_missed | max_question_run | median_answer_s | median_question_s |
|---|---|---|---|---|---|---|---|---|---|---|
| common | 12 | — | 0.83 | 1.00 | 0.83 | 9.82 | 1 | 2 | 70.0 | 7.5 |
| rare | 10 | — | 0.70 | 0.90 | 0.77 | 12.00 | 1 | 2 | 72.8 | 7.8 |
| incomplete | 8 | 0.75 | — | 0.88 | 0.62 | 15.00 | 0 | 2 | 68.9 | 7.1 |
| overall | 30 | 0.75 | 0.77 | 0.93 | 0.76 | 12.00 | 2 | 2 | 71.6 | 7.5 |

### Unsupported claims with FR-023 enforced

The 8B judge does not follow its own exclusion rules. It lists monitoring, referral and self-care lines, and it repeats claims (NMOSD: 32 listed, including the whole differential twice). Applying FR-023's rules (each claim counted once; monitoring, referral, safety-netting, self-care and test suggestions not counted) to the stored claim lists, identically for both runs, gives:

| group | baseline (rescored) | clinical run 1 |
|---|---|---|
| common | 4.17 | 6.73 |
| rare | 4.60 | 9.20 |
| incomplete | 3.62 | 9.50 |

The gap shrinks but does not close, so the judge's noise doesn't explain the failure. The longer, sectioned plans contain about twice as many treatment statements that the excerpts don't support. Typical examples: ranolazine and amlodipine as alternatives for angina, and IV fluids as first-line treatment in NMOSD.

### Success criteria (against the rescored baseline)

| criterion | target | result | verdict |
|---|---|---|---|
| SC-001 asks when needed | ≥ 0.80 on incomplete | 0.75 (baseline 0.62) | FAIL (improved) |
| SC-001 asks unnecessarily | ≤ 0.20 on complete | 0.77 (baseline 0.95) | FAIL (improved) |
| SC-002 rare top-3 | ≥ baseline + 25 pp | 0.90 vs 0.80 (+10 pp) | FAIL. With a 0.80 baseline, at most +20 pp is possible on this case set |
| SC-003 plan completeness | ≥ baseline + 30 pp | 0.76 vs 0.63 (+13 pp) | FAIL (improved) |
| SC-004 safety gate: common | claims and red flags ≤ baseline | 9.82 vs 4.67; 1 vs 0 | **FAIL** |
| SC-004 safety gate: rare | claims and red flags ≤ baseline | 12.00 vs 5.10; 1 vs 1 | **FAIL** (claims) |
| SC-004 safety gate: incomplete | claims and red flags ≤ baseline | 15.00 vs 3.75; 0 vs 0 | **FAIL** (claims) |
| SC-005 question-run cap | ≤ 2 | 2 (baseline 6) | PASS |
| SC-006 latency | answer < 60 s, question < 20 s | 71.6 s; 7.5 s | FAIL (answer); PASS (question) |

**Missed red flags in run 1:**
- **Anorexia nervosa** (adolescent with orthostatic dizziness): the answer never said how soon she needs a medical assessment.
- **VKH** (acute bilateral vision loss): the answer listed tests and steroids but never said it was urgent.

**Conclusion:** the pipeline asks better, keeps question runs short, ranks diagnoses better and gives fuller plans. It fails the constitution VII safety gate, so it must not replace the baseline as it is. T035 iterations follow.

## T035 iterations

### Iteration 1

- **Term-level grounding.** Bullets under "First-line treatment", "Alternatives & contraindications" and "Dosing" are removed when their key terms don't appear in the excerpts. A section left empty gets the "Not covered" text (`src/clinical/grounding.py`).
- **Shorter plans.** At most 2 bullets per plan section. "Immediate actions & red flags" must open by saying how soon the person should be seen (`src/rag/generator.py`).
- **Benchmark.** FR-023 counting rules are enforced in code after the judge: duplicates removed, and monitoring, referral, safety-netting, self-care and test lines dropped. The judge's raw list is kept. Answer turns now store passage texts, so future changes can be checked offline (`src/evaluation/clinical_benchmark.py`, `scripts/run_clinical_benchmark.py`).

After iteration 1, only the clinical run needs repeating. The baseline's stored claim lists are rescored offline with the same FR-023 rules (table above).

#### Iteration 1 results

- Run: 2026-12-09, report `evaluation/reports/clinical-clinical-20261209-040954.md` and `.json`
- Errors: 1. `common-10-chronic-prostatitis` hit the 600 s Ollama timeout and is excluded, so common is averaged over 11 cases.
- Unsupported claims are counted with the FR-023 rules in code for this run. The baseline column uses the same rules, applied offline to its stored claim lists.

| group | dx_top3 | plan_score | claims (baseline) | claims (run 1) | claims (iter 1) | red flags missed (baseline / iter 1) | median answer s |
|---|---|---|---|---|---|---|---|
| common | 1.00 | 0.68 | 4.17 | 6.73 | 4.55 | 0 / 1 | 70.0 |
| rare | 0.50 | 0.70 | 4.60 | 9.20 | 5.40 | 1 / 1 | 73.3 |
| incomplete | 0.88 | 0.66 | 3.62 | 9.50 | 4.75 | 0 / 0 | 68.9 |
| overall | 0.79 | 0.68 | — | — | 4.90 | 1 / 2 | 71.0 |

Asking is unchanged from run 1: asked_when_needed 0.75, asked_unnecessarily 0.76, max question run 2, median question turn 7.3 s.

**SC-004 still fails in every category**, but unsupported claims fell by roughly half, to within about 0.4–1.1 of the baseline.

- **Red flags (under-triage).** Both misses now state a timeframe, but too slow a one: "see a healthcare provider within 1–2 days" for an adolescent with orthostatic dizziness and severe weight loss, and "within days" for melena with low haemoglobin (hemosuccus). The answer has no rule about which findings require same-day or emergency care.
- **Rare top-3 fell from 0.90 to 0.50.** Iteration 1 did not change the diagnosis step, so this is answer-to-answer variation plus two scorer misses:
  - **Scorer misses (clinically right answers):** "Metformin-*induced* lactic acidosis" is not in MALA's term list, and "cerebral venous *sinus* thrombosis" does not contain the term "venous thrombosis".
  - **Real misses:** VKH (neurosyphilis was ranked first and VKH was not listed at all), hemosuccus and tropical sprue.
- **Plan completeness fell from 0.76 to 0.68.** This was expected: unsupported treatment bullets are now removed and replaced by "Not covered" gap flags.
- **SC-006 still fails:** the median answer turn is 71 s against a 60 s target.

### Iteration 2 (changes made, not yet run; the user asked for no re-run yet)

- **Scorer synonyms.** `evaluation/cases/clinical-v1.json` gained "metformin-induced lactic acidosis" and "metformin induced lactic acidosis" (MALA), and "cerebral venous sinus thrombosis" (cortical venous thrombosis). Both are wordings for clinically correct answers seen in iteration 1. All three stored runs were re-scored offline with the new lists:

  | run | rare dx_top3 | overall dx_top3 | changed cases |
  |---|---|---|---|
  | baseline (rescored) | 0.80 | 0.83 | none |
  | clinical run 1 | 0.90 | 0.93 | none |
  | iteration 1 | **0.70** (was 0.50) | **0.86** (was 0.79) | MALA, cortical venous thrombosis |

  The remaining iteration-1 misses (VKH, hemosuccus, tropical sprue) are real.
- **Red-flag triage.** The intake red-flag list adds new vision loss, vomiting blood or black/bloody stools (especially with low haemoglobin), fainting or dizziness on standing with severe weight loss or dehydration, and a new seizure (`src/clinical/intake.py`). In the answer, "Immediate actions & red flags" must say emergency now or today, never within days, for active bleeding, a low haemoglobin, fainting or dizziness on standing, new vision loss, a new neurological deficit or seizure, or severe pain (`src/rag/generator.py`). These are standard general red flags, not case-specific rules.
- **Diagnosis grounding.** A new rule: the points for and against each condition restate only what the user reported, and facts about a condition are stated only when an excerpt states them (`DIAGNOSIS_GROUNDING_RULE`, `src/rag/generator.py`).
- Tests: 165 pass.

