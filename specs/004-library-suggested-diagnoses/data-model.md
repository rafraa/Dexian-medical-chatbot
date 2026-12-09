# Data Model: Library-Suggested Diagnoses

## CaseRecord (changed, `src/clinical/intake.py`)

| Field | Type | Rules |
|---|---|---|
| `clinical_findings` | `list[str]` | New. The case's findings in clinical terms. Blank strings are dropped and the list is cut at 10 items (`MAX_CLINICAL_FINDINGS`). If the list is missing or empty after cleaning, it is set to `positives` (also cut at 10). A finding with no clear clinical term keeps the patient's words (prompt rule, FR-001). |

All other CaseRecord fields are unchanged.

## LibraryCandidate (new, `src/clinical/candidates.py`)

| Field | Type | Rules |
|---|---|---|
| `name` | `str` | The chapter title, stripped. Must pass `is_condition_title` (research R3). |
| `key` | `str` | `normalize_name(name)` (R4). Unique within one suggestion list. |
| `source` | `str` | The chapter's file path, as stored in the passage payload. |
| `score` | `float` | The search similarity of the chapter's best passage. |

`suggest_candidates(findings: list[str], *, limit=5, search_limit=15) -> list[LibraryCandidate]`:
- At most `limit` candidates, in search order.
- Returns `[]` when `findings` is empty or the search raises (except `OllamaUnavailableError`, which is re-raised as everywhere else).

## DifferentialEntry (changed, `src/clinical/differential.py`)

| Field | Type | Rules |
|---|---|---|
| `name` | `str` | Unchanged. Non-empty. |
| `kind` | `"common" \| "rare" \| "cant_miss"` | Unchanged. |
| `supporting` | `list[str]` | The text of the findings in `explains` when marks are present; otherwise the model's own `supporting` list. |
| `conflicting` | `list[str]` | The text of the findings in `contradicts`, followed by the model's free-text `conflicting` points, with duplicates removed. |
| `explains` | `tuple[int, ...]` | New. 1-based finding numbers in 1..n, deduped and sorted. Numbers also present in `contradicts` are removed. |
| `contradicts` | `tuple[int, ...]` | New. 1-based finding numbers in 1..n, deduped and sorted. |
| `source` | `"model" \| "library"` | New. "library" if the entry's normalised name matches an offered library candidate, otherwise "model". (Implementation note: "both" was dropped. With the candidates already in the prompt, there is no way to tell whether the model would have proposed a name without them.) |

## DifferentialResult (new)

| Field | Type | Rules |
|---|---|---|
| `entries` | `list[DifferentialEntry]` | Ranked by `rank_by_coverage`, at most `MAX_ENTRIES` (6). Parsing rules as today: at least 3 entries, or `[]`. |
| `rejected` | `list[str]` | The library candidate names the model rejected, plus any it left unmentioned (logged). |
| `library_candidates` | `list[LibraryCandidate]` | The candidates offered to the model, kept for the benchmark record. |

`build_differential(record, candidates=())` returns `DifferentialResult`. The pipeline and the benchmark use `.entries` where they used the list before.

## Coverage ranking (`rank_by_coverage`)

Sort key per entry, ascending: `(-len(explains), len(contradicts), original_index)`.
- If no entry has any marks, the model's order is kept unchanged (fallback, FR-009).
- The function is pure and does not touch `kind`.

## Benchmark case record (changed, `src/evaluation/clinical_benchmark.py`)

| Field | Type | Rules |
|---|---|---|
| `library_candidates` | `list[str]` | Candidate names offered on the answering turn. `[]` for ask-only turns. |
| `candidate_hit` | `bool \| null` | True if any candidate matches the expected diagnosis or a synonym (the existing matcher). Null when the case has no expected diagnosis. |

The report summary adds `candidate_recall` per category: the mean of the non-null `candidate_hit` values.

## Manual rare cases (`evaluation/cases/manual-rare.json`)

```json
{"cases": [{"id": "lemierre", "text": "...", "clinical_findings": ["..."], "expected": ["Lemierre syndrome", "..."]}]}
```
