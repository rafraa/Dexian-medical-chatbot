# Research: Library-Suggested Diagnoses

## R1 Where to restate findings in clinical terms

- **Decision**: add a `clinical_findings` field (a list of strings, at most 10) to the intake step's JSON output. If it is empty or missing, fall back to the intake's `positives`.
- **Rationale**:
  - Intake already reads the whole conversation once per turn in JSON mode, so one more field costs a few output tokens, not a new call. That protects the 30 s budget (SC-005).
  - The findings are needed before the differential, both to search the library and to number the findings for marking, so they can't come from the differential call.
- **Alternatives considered**:
  - **A separate restating call**: adds roughly 10–20 s.
  - **Merging it into the differential call**: too late, because the candidates must already be in that prompt.

## R2 Candidate search

- **Decision**: one search with `"; ".join(clinical_findings)` through `search_chunks(query, limit=15)`, which already keeps the best passage per source. Take each result's `title`, keep those that pass the title filter (R3), and keep the first 5 after normalisation and dedupe (R4).
- **Rationale**:
  - Reuses the single search path (constitution V).
  - Searching on findings, not the narrative summary, matches the way chapters describe a presentation.
  - Taking 15 sources leaves room for filtered-out anatomy and procedure titles.
  - The 003 spot-check showed condition chapters ranking at the top for findings-style queries (Lemierre at #1).
- **Alternative considered**: one search per finding, then a vote. That means more embedding calls and favours chapters that mention common single findings (fever, pain).

## R3 Title filter (FR-003)

- **Decision**: a conservative rule-based filter, `is_condition_title(title, source)`, that rejects:
  - titles beginning with a non-disease StatPearls prefix: "Anatomy", "Physiology", "Histology", "Embryology", "Biochemistry", "Neuroanatomy", "Genetics,", "Nursing"
  - titles containing a procedure or technique word: "Technique", "Procedure", "Injection", "Ultrasound", "Ultrasonography", "Imaging", "Radiograph", "Anesthesia", "Block", "Surgery", "Placement", "Insertion", "Evaluation", "Assessment", "Interpretation"
  - the table-of-contents file (`TOC.nxml`) and empty titles

  Drug monographs are not filtered, because there is no reliable title rule for them. The diagnosis step rejects them (FR-004).
- **Rationale**: a false reject drops a real condition, and that loss can't be recovered. A false keep costs one rejected candidate in the prompt. So the filter is conservative, and the model makes the final call.
- **Alternative considered**: a model call that classifies titles. It adds latency, and the rules cover the obvious cases.

## R4 Name normalisation and dedupe (FR-007)

- **Decision**: `normalize_name` makes names lowercase, drops possessive `'s`, turns punctuation into spaces, collapses whitespace, and strips a leading "acute " only for the comparison key. For example, "Lemierre's Syndrome" and "lemierre syndrome" share a key. Library candidates whose key matches one of the model's entries are merged (source "both").
- **Rationale**: it catches the common variants without a synonym table. The benchmark's own synonym lists still apply when scoring.

## R5 Marked differential and ranking (FR-004 to FR-006)

- **Decision**: the differential prompt shows the findings numbered `F1..Fn` and lists the library candidates.
  - **Model output**: each entry carries `explains: [int]` and `contradicts: [int]`, in addition to `name`, `kind` and `conflicting` (free-text points against). A top-level `rejected: [string]` lists the library candidates it turns down.
  - **Validation in code**:
    - Numbers outside 1..n are dropped, and a finding marked both explains and contradicts counts as contradicts.
    - `supporting` is derived from the explained findings' text, so the answer still shows the reasons for each diagnosis (US2 scenario 3).
    - A library candidate the model neither ranks nor rejects is treated as rejected and logged.
  - **Ranking**: `rank_by_coverage` sorts by (most explained, fewest contradicted, model's own order) and keeps the top 6 (`MAX_ENTRIES`).
- **Rationale**:
  - Small models are poor at weighing several findings at once but reasonable at per-item yes/no marking. Counting and sorting in code is deterministic and testable (SC-006).
  - Integer references keep the output short (latency) and easy to validate.
- **Alternatives considered**:
  - **Free-text marks matched back to findings**: fragile.
  - **A separate verification call per candidate**: multiplies latency.
- **Fallback**: if every entry lacks marks, keep the model's own order (FR-009). If the JSON is unusable, `build_differential` returns `[]` as today.

## R6 Latency budget (SC-005)

- **Decision**:
  - The candidate search is one embedding of a short query plus one local search, under 1 s once the library is loaded.
  - The differential output grows by about 6 short integer lists and a rejected list.
  - Thinking stays on (as today) because marking benefits from it.
  - If the benchmark shows more than +30 s, the first lever is to lower the library candidate cap from 5 to 3.
- **Rationale**: measure first, then tune one parameter.

## R7 SC-001 offline check

- **Decision**: `scripts/check_candidates.py` reads `evaluation/cases/manual-rare.json`, where each case has its patient text, hand-written `clinical_findings` and expected diagnosis names. It runs `suggest_candidates` against the active library and prints the candidates with a hit or miss per case.
  - `--live` also runs the real intake step on the patient text first, which checks R1's restating end to end. It uses the GPU for under a minute, so announce it first.
  - The server must be stopped, because of the single-process library lock.
- **Rationale**: the default mode needs only the embedding model, so it is quick and deterministic. `--live` checks the model's own restating.

## R8 Benchmark comparison

- **Decision**: the "before" run is the current pipeline on `qdrant_data_full`. That is 003's T017, so one run serves both features. The "after" run is this feature on the same library.
  - Each case record gains `library_candidates` and `candidate_hit` (expected diagnosis or a synonym found among the candidates).
  - The report adds candidate recall per category.
- **Rationale**: candidate recall separates search misses (the library never suggested it) from reasoning misses (it was suggested but the model rejected or under-ranked it). This tells the next feature where to work.
