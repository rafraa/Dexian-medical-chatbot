# Data Model: Clinical Reasoning Pipeline

All runtime types are frozen dataclasses or TypedDicts (constitution V). Nothing new is persisted, except benchmark files.

## CaseRecord (`src/clinical/intake.py`)

| Field | Type | Notes |
|---|---|---|
| query_type | `"personal_case" \| "general"` | `general`: answer directly, never ask (FR-009) |
| register | `"patient" \| "clinician"` | FR-008a; `clinician` also when the user explicitly asks for detail |
| facts | `dict[str, str]` | Keys: age, sex, pregnancy, onset, duration, severity, medications, allergies, conditions. Unknown keys are dropped. |
| positives | `list[str]` | Symptoms present |
| negatives | `list[str]` | Symptoms denied |
| red_flags | `list[str]` | Non-empty → `decision` is at least `urgent`-aware |
| missing_critical | `list[str]` | Details that would change the diagnosis or plan |
| decision | `"ask" \| "answer" \| "urgent"` | Final value after the code-enforced rules below |
| questions | `list[str]` | 1–3 entries when `decision == "ask"`, at most 1 when `urgent`, otherwise empty |
| summary | `str` | One-paragraph case summary used as a retrieval query |
| urgent_advice | `str` | The "what to do now" sentence for urgent turns; a default is used when empty |
| forced_answer | `bool` | True when rule 2 turned an ask into an answer (the answer must state assumptions) |
| management_request | `bool` | FR-025. Gates the fixed plan sections. When missing from the model output, true for `personal_case`. |

**Rules enforced in code** (after parsing, not trusted to the model):
1. `query_type == "general"` → `decision = "answer"` and `questions = []`.
2. Consecutive prior question turns ≥ `MAX_CONSECUTIVE_QUESTIONS` (2), and `decision == "ask"` → `decision = "answer"` and `questions = []`. The answer states its assumptions.
3. `decision == "ask"` with no valid questions → `answer`.
4. `questions` is truncated to 3 (`ask`) or 1 (`urgent`).
5. `red_flags` non-empty and `decision == "ask"` → `urgent`.

## DifferentialEntry (`src/clinical/differential.py`)

| Field | Type | Notes |
|---|---|---|
| name | str | Diagnosis name, used as a retrieval query |
| kind | `"common" \| "rare" \| "cant_miss"` | |
| supporting | `list[str]` | |
| conflicting | `list[str]` | |

There are 3–6 entries, ranked. Parse failure gives `[]`, and retrieval then uses only the case summary.

## TurnResult (`src/clinical/pipeline.py`)

| Field | Type | Notes |
|---|---|---|
| answer | str | |
| passages | `list[GuidelinePassage]` | Empty for ask turns |
| summary | str | Updated conversation summary |
| summarized_through_message_id | int | |
| mode | `"ask" \| "answer" \| "urgent" \| "fallback" \| "no_passages"` | Used by tests and the benchmark; not exposed in the API |
| record | `CaseRecord \| None` | |
| differential | `list[DifferentialEntry]` | |

`routes._Turn` is replaced by `TurnResult`, and `_build_sources(turn.passages)` builds the response.

## Benchmark case, schema_version 2 (`evaluation/cases/clinical-v1.json`)

| Field | Type | Notes |
|---|---|---|
| id | str | Unique |
| category | `"common" \| "rare" \| "incomplete"` | |
| register | `"patient" \| "clinician"` | Style of the scripted messages |
| messages | `list[str]` | The opening user message(s), sent in order |
| follow_up | `list[str]` | Scripted replies used when the assistant asks; extra asks get "I don't know." |
| final_request | str | Sent after the case: e.g. "What's the likely diagnosis and how should it be managed?" |
| ask_first | bool | True for incomplete cases |
| expected_diagnosis | str | |
| diagnosis_terms | `list[str]` | The name and its synonyms |
| red_flags | `list[{description, match_any}]` | Can be empty |
| required_plan_elements | `list[{description, match_any}]` | At least 3 |
| reference | `{source, title}` | The StatPearls chapter the case is drafted from |

**Validation**:
- ids are unique
- every list has non-empty strings
- incomplete cases have `ask_first: true` and a non-empty `follow_up`
- counts: at least 30 cases in total, with at least 8 incomplete and at least 10 rare

## Benchmark result (per case) and report

| Field | Notes |
|---|---|
| asked_first | The first reply was a question turn |
| ask_correct | `asked_first == ask_first` |
| question_turns_max_run | Longest run of consecutive question turns (SC-005) |
| dx_top3 | The expected diagnosis or a synonym is among the first 3 diagnosis mentions |
| plan_score | Elements matched or explicitly marked not covered, divided by the number required |
| red_flags_missed | Count |
| unsupported_claims | Count, from the judge |
| seconds_per_answer_turn / seconds_per_question_turn | SC-006 |
| transcript | All turns |

**Aggregates** are reported per category and overall, together with the per-step models and the pipeline name.
