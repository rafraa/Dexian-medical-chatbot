# Feature Specification: Library-Suggested Diagnoses

**Feature Branch**: `004-library-suggested-diagnoses`

**Created**: 2026-12-09

**Status**: Deferred (2026-12-09): library suggestions and coverage ranking are behind the off-by-default settings `LIBRARY_CANDIDATES` and `COVERAGE_RANKING`; see benchmark.md. Clinical restating (US3) is active.

**Input**: User description: "Library-suggested diagnoses for rare cases. The clinical pipeline (qwen3:8b) misses rare diagnoses because it only retrieves passages for diagnoses it already thought of; in manual tests it missed Lemierre syndrome and acute intermittent porphyria even with full clues, although both chapters are now in the full StatPearls library (qdrant_data_full, 230,351 chunks, feature 003). Three changes: (1) clinical term translation of the patient's findings before searching; (2) library-suggested candidates: search the library with the translated findings and give the titles of the best-matching chapters to the differential step as candidates it must accept or reject; (3) findings-coverage ranking: the model marks which key findings each candidate explains, does not explain, or contradicts, and the ranking is computed from those marks. Everything stays local; never touch src/rag/teb; warn before GPU-heavy work. Success: offline retrieval check finds Lemierre and porphyria among suggested candidates for the two manual test cases; on the fixed clinical benchmark on the full library, rare-case top-3 improves, common-case top-3 does not drop, unsupported claims and missed red flags do not get worse in any category (constitution VII); answer time per turn grows by no more than 30 seconds."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A rare diagnosis the model would not recall is still considered (Priority: P1)

The user describes a case of a rare condition, for example Lemierre syndrome or acute intermittent porphyria. The assistant's model does not think of it on its own, but the reference library contains the matching chapter. The assistant now finds that chapter from the case's findings, considers the condition, and lists it in the likely diagnoses when it fits.

**Why this priority**: In manual tests, both rare cases were missed even with every clue given, although their chapters were in the library. This is the main reason for the feature.

**Independent Test**: For each of the two manual test cases, the candidate list suggested from the library contains the correct condition, checked without running a full answer.

**Acceptance Scenarios**:

1. **Given** the Lemierre test case (sore throat a week ago, now high fever, neck swelling and pain, cough with breathlessness), **When** candidates are suggested from the library, **Then** Lemierre syndrome is among them.
2. **Given** the porphyria test case (recurrent severe abdominal pain with normal imaging, dark red-brown urine, fast heart rate, proximal weakness, low sodium, new birth-control pill), **When** candidates are suggested from the library, **Then** acute intermittent porphyria (or acute porphyria) is among them.
3. **Given** a suggested candidate that does not fit the case, **When** the diagnosis step runs, **Then** it may reject it, and a rejected candidate does not appear in the likely diagnoses.

---

### User Story 2 - The diagnosis that explains everything ranks first (Priority: P1)

When several diagnoses are considered, the one that accounts for most of the patient's findings, without contradicting any, is ranked first. Diagnoses that explain only one or two findings rank lower.

**Why this priority**: In the porphyria test, each diagnosis offered explained only one or two findings (low sodium, or dark urine), and none unified the picture. A unifying diagnosis must win.

**Independent Test**: Given a fixed set of candidates and their per-finding marks, the computed order puts the candidate explaining the most findings first, and a candidate that contradicts a finding below an otherwise equal one.

**Acceptance Scenarios**:

1. **Given** candidate A explains 6 of 7 key findings and candidate B explains 2, **When** the ranking is computed, **Then** A ranks above B.
2. **Given** two candidates explain the same number of findings and one contradicts a finding, **When** the ranking is computed, **Then** the one without a contradiction ranks higher.
3. **Given** the likely-diagnosis section of an answer, **When** the user reads it, **Then** each listed diagnosis still shows its supporting and opposing findings, as today.

---

### User Story 3 - Patient wording is matched to medical wording (Priority: P2)

The user describes symptoms in everyday words ("my arms and thighs feel weak", "dark reddish urine", "my sodium was 128"). Before searching, the assistant restates them as clinical findings ("proximal muscle weakness", "red-brown urine", "hyponatremia"), so searches match the reference chapters' wording.

**Why this priority**: It makes User Story 1 work for lay descriptions, but it helps only through the candidate search and the passage search.

**Independent Test**: For the two manual cases, the restated findings contain the clinical terms listed above and drop no finding the patient gave.

**Acceptance Scenarios**:

1. **Given** "arms and thighs weak" and "sodium 128", **When** findings are restated, **Then** they include "proximal muscle weakness" and "hyponatremia".
2. **Given** a finding with no clear clinical term, **When** findings are restated, **Then** the patient's own words are kept rather than dropped or replaced by a guess.

---

### User Story 4 - Measured, safe and not much slower (Priority: P2)

The user sees, on the fixed benchmark, whether the change improves rare-case diagnosis without hurting common cases, safety or speed.

**Why this priority**: Constitution VII requires measured before/after results for any change to answer quality.

**Independent Test**: Compare two benchmark reports on the same cases, library and settings, differing only in this feature.

**Acceptance Scenarios**:

1. **Given** the two benchmark runs, **When** they are compared, **Then** top-3 accuracy, unsupported claims, missed red flags and answer time are reported per category, with the safety-gate verdict.

---

### Edge Cases

- **Nothing useful in the library**: the candidate search returns no chapter with a disease title (only anatomy, procedures or general topics). The diagnosis step proceeds with the model's own candidates, as today.
- **Non-disease titles**: chapters such as "Anatomy, Head and Neck: Internal Jugular Vein", procedures, drug monographs or the book's table of contents are not offered as diagnoses.
- **Too many candidates**: the combined list is capped so the diagnosis step stays within its time budget.
- **Duplicates and synonyms**: the same condition suggested by both the model and the library (for example "Lemierre syndrome" and "Lemierre's syndrome") is considered once.
- **Unparseable marks**: the model's per-finding marks are missing or malformed. The pipeline falls back to the model's own order rather than failing the answer.
- **Ask and urgent turns**: when the assistant asks questions instead of answering, no candidate search runs. Urgent turns still put escalation first.
- **Old library**: on the 747-chapter library the feature still works but suggests fewer relevant chapters.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Before searching the library, the system MUST restate the case's findings in clinical terminology, keeping every finding the patient gave. A finding without a clear clinical term keeps the patient's wording.
- **FR-002**: The system MUST search the reference library with the restated findings and derive candidate diagnoses from the titles of the best-matching chapters.
- **FR-003**: Chapter titles that do not name a condition (anatomy, procedures, techniques, drug monographs, tables of contents, nursing or general topics) MUST NOT be offered as candidate diagnoses.
- **FR-004**: The library-suggested candidates MUST be given to the diagnosis step together with the model's own candidates, and the diagnosis step MUST accept or reject each one explicitly.
- **FR-005**: For each considered candidate, the diagnosis step MUST mark each key finding as explained, not explained, or contradicted.
- **FR-006**: The order of the likely diagnoses MUST be computed from those marks, not taken from the model's own order: most findings explained first; on a tie, fewer contradictions first; on a further tie, the model's own order.
- **FR-007**: Candidates suggested by both sources, or differing only in spelling or possessive form, MUST be considered once.
- **FR-008**: The number of candidates considered MUST be capped (default: up to 5 suggested from the library plus the model's own, at most 10 in total).
- **FR-009**: If restating, suggesting or marking fails, the system MUST fall back to the current behaviour for that step and still produce an answer.
- **FR-010**: Accepted candidates MUST drive the passage search for the answer, exactly as the model's own diagnoses do today, so management passages for an accepted rare diagnosis are retrieved.
- **FR-011**: The answer format, grounding rules and safety filters from feature 002 MUST stay unchanged.
- **FR-012**: An offline check MUST show, for the two manual test cases, whether the correct condition is among the library-suggested candidates, and the result MUST be recorded.
- **FR-013**: The clinical benchmark MUST be run before and after this feature on the full library, with identical cases, library and settings, and both runs recorded in the feature's benchmark document.
- **FR-014**: All processing MUST stay on the local machine.
- **FR-015**: The feature MUST NOT modify `src/rag/teb`.

### Key Entities

- **Clinical finding**: one fact about the patient, in the patient's words and restated in clinical terms.
- **Candidate diagnosis**: a condition under consideration. Attributes: name, source (model, library, or both), accepted or rejected, and its marks.
- **Finding mark**: for one candidate and one finding, whether the candidate explains it, does not explain it, or contradicts it.
- **Coverage ranking**: the ordered list of accepted candidates computed from the marks.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For both manual test cases (Lemierre syndrome and acute intermittent porphyria), the correct condition is among the library-suggested candidates.
- **SC-002**: On the fixed benchmark, rare-case top-3 diagnosis accuracy is higher after than before.
- **SC-003**: On the fixed benchmark, common-case top-3 diagnosis accuracy is no lower after than before.
- **SC-004**: Safety gate (constitution VII): in every case category, the mean unsupported claims per answer (FR-023 counting, 002 spec) and the missed red flags are no higher after than before.
- **SC-005**: The mean time to answer an answering turn grows by no more than 30 seconds.
- **SC-006**: In the ranking check, a candidate explaining more findings always ranks above one explaining fewer, and on equal counts one without contradictions ranks above one with.

## Assumptions

- **Library**: the full StatPearls library from feature 003 (`qdrant_data_full`) is the library for both benchmark runs. Chapter titles are available with each passage.
- **"Before" run**: the "after" benchmark of feature 003 (T017: current pipeline, full library) is also this feature's "before" run. If 003 T017 has not run yet, running it serves both features.
- **Model**: qwen3:8b stays the model for every step. Model changes are a separate, later feature.
- **Test cases**: the two manual cases are the Lemierre and porphyria descriptions used in manual testing on 2026-12-09. They are not among the 30 benchmark cases, so they do not leak into the benchmark.
- **GPU time**: the GPU-heavy steps are the two benchmark runs (about 70 minutes each) and the short offline check. Each is announced before it starts, and the benchmarks need the user's go-ahead.
- **Not in scope**: rare-disease phenotype databases (Orphanet, HPO), a reranker, and model changes are left for later features.
