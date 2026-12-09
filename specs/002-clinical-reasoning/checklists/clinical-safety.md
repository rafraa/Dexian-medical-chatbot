# Clinical Safety & Quality-Measurement Checklist: Clinical Reasoning Pipeline

**Purpose**: Unit tests for the requirements. They check whether the spec and plan define safe questioning, escalation, grounding, gap flagging, fallback and benchmark validity well enough to implement and verify.
**Created**: 2026-12-08
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md)

> Ownership: `[x]` means a reviewer judged that the *requirement* is adequately written. It does not mean the implementation is complete. `/speckit-implement` reads this file but never changes it.

## Questioning Behaviour

- [ ] CHK001 - Is "missing details critical to the diagnosis" defined with criteria or examples precise enough to decide ask vs answer consistently? [Clarity, Spec §FR-004, §FR-005]
- [ ] CHK002 - Is "ordered by diagnostic value" defined, or left to model judgment, and is that choice stated? [Clarity, Spec §FR-006]
- [ ] CHK003 - Is a "question turn" defined in one place, so that the cap (FR-007), the benchmark's asked-first score and SC-005 all count the same thing? [Consistency, Spec §FR-007, Plan R3]
- [ ] CHK004 - Do the requirements state what the assistant must assume, and how it must word those assumptions, when it answers after the 2-question cap? [Completeness, Spec §FR-007]
- [ ] CHK005 - Is it specified whether the question cap resets after an answer turn, or after the user changes topic within the same conversation? [Gap, Edge Case]
- [ ] CHK006 - Are the requirements for general-knowledge questions (FR-009) distinguished clearly enough from personal cases phrased impersonally ("what should someone with X do?")? [Ambiguity, Spec §FR-009]

## Urgent Red Flags

- [ ] CHK007 - Is the set of red flags that must trigger urgent advice defined or referenced, or is it left entirely to the model? [Gap, Spec §FR-008]
- [ ] CHK008 - Is the required wording or placement of urgent advice ("begins with") measurable? [Measurability, Spec §FR-008]
- [ ] CHK009 - Is the "urgent with at most 1 question" rule in Edge Cases consistent with FR-006 and FR-008? [Consistency, Spec §Edge Cases]
- [ ] CHK010 - Are the requirements explicit that urgent advice must not be suppressed by the question cap, by register adaptation or by the fallback path? [Coverage, Gap]
- [ ] CHK011 - Is urgent behaviour defined when red flags appear only in an earlier turn and not in the current message? [Edge Case, Gap]

## Grounding & Unsupported Claims

- [ ] CHK012 - Is "unsupported claim" defined with a counting rule (per sentence, per assertion, per drug or dose) so the judge's score is reproducible? [Measurability, Spec §FR-002, §SC-004]
- [ ] CHK013 - Do the requirements state which passages count as "the references" for grounding: all retrieved passages, or only those passed to the answer step? [Clarity, Spec §FR-013]
- [ ] CHK014 - Is it specified how plain-language (patient-register) answers keep the grounding guarantees while simplifying content? [Consistency, Spec §FR-008a, §FR-013]
- [ ] CHK015 - Is it stated whether the internal differential (which may name conditions absent from the references) may appear in the answer, and under what grounding rule? [Ambiguity, Spec §FR-010, Constitution I]

## Plan Gap Flagging

- [ ] CHK016 - Is the exact list and order of plan sections specified once and referenced by both FR-012 and the benchmark? [Consistency, Spec §FR-012, §US4]
- [ ] CHK017 - Is the required "not covered" wording fixed, so that gap flags are detectable and distinguishable from real content? [Measurability, Spec §US4-AS2]
- [ ] CHK018 - Are the requirements clear on whether patient-register answers must include every plan section, or a defined subset? [Ambiguity, Spec §FR-008a, §FR-012]
- [ ] CHK019 - Is a "management request" defined, so it is clear when the full plan structure is required and when a shorter answer is acceptable? [Clarity, Spec §FR-012]

## Fallback Behaviour

- [ ] CHK020 - Is "unusable output" defined for each step (intake, differential) with concrete conditions? [Clarity, Spec §FR-016]
- [ ] CHK021 - Is the fallback behaviour specified for a partial failure: intake succeeds but the differential fails? [Coverage, Exception Flow, Gap]
- [ ] CHK022 - Do the requirements state whether fallbacks must be observable (logged or counted in the benchmark) so that silent degradation is detectable? [Gap, Non-Functional]
- [ ] CHK023 - Is the boundary between "fall back" and "return a service-unavailable error" defined unambiguously for every failure type? [Clarity, Spec §FR-016]

## Benchmark Validity

- [ ] CHK024 - Is the case mix (counts per category) specified, and justified as representative of the three weaknesses? [Completeness, Spec §FR-001]
- [ ] CHK025 - Is the scripted behaviour of the simulated patient (follow-up replies, "I don't know" for unanticipated questions) specified so that runs are reproducible? [Clarity, Plan R7, Gap]
- [ ] CHK026 - Are the "top-3 diagnosis" matching rules (synonyms, ordering, mentions that rule a diagnosis out) defined precisely enough to avoid false matches? [Measurability, Spec §FR-002]
- [ ] CHK027 - Is it acknowledged that the cases are unreviewed and drafted by Claude, and is the risk of matching bias stated in the assumptions? [Assumption, Spec §Clarifications]
- [ ] CHK028 - Is run-to-run variance addressed (model sampling), for example with fixed seeds or temperature, or repeated runs, before improvements are declared? [Gap, Spec §SC-002, §SC-003]
- [ ] CHK029 - Is the SC-004 safety gate expressed with an exact comparison rule (per category, absolute counts or rates, tolerance)? [Clarity, Spec §SC-004]
- [ ] CHK030 - Is it specified that the baseline pipeline must stay runnable after the change, so that comparisons remain possible? [Completeness, Plan R7]

## Non-Functional

- [ ] CHK031 - Are the SC-006 latency targets defined for specific conditions: model already loaded vs a cold start, and the same model for all steps vs a different model per step? [Clarity, Spec §SC-006]
- [ ] CHK032 - Are privacy requirements re-affirmed for benchmark transcripts and reports, which may resemble patient data, in terms of where they are stored and whether git tracks them? [Gap, Constitution II]

## Notes

- Generated as a reviewer gate before `/speckit-tasks`. The items are questions about the requirements, not about implementation tests.
