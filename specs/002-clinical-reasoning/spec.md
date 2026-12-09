# Feature Specification: Clinical Reasoning Pipeline

**Feature Branch**: `002-clinical-reasoning`
**Created**: 2026-12-08
**Status**: Draft
**Input**: User description: "Make Dexian ask for missing information like a doctor, catch rare and can't-miss diagnoses, and give complete, honest treatment plans. Measure every change on a fixed benchmark; stay fully local."

## Clarifications

### Session 2026-12-08

- Q: Who is Dexian mainly talking to: patients describing their own symptoms, or clinicians/students working through cases? → A: Both. Patients get plain-language answers focused on likely causes and next steps. Users who write like a clinician, or ask for it, get the full ranked differential and the detailed plan.
- Q: Who writes the benchmark cases? → A: Claude drafts them, each tied to a chapter in the reference library. They are used for the baseline without a separate review step.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Measurable answer quality (Priority: P1)

The maintainer runs one command and gets a scored report for a fixed set of clinical cases. The report covers whether the assistant asked when it should have, found the right diagnosis, gave a complete plan, made unsupported claims, or missed red flags. The maintainer can compare the report with an earlier one.

**Why this priority**: every other story is a quality change. Without a fixed benchmark there is no way to show they help or to catch a safety regression (constitution VII).

**Independent Test**: run the benchmark twice on the same configuration. Both runs use the same cases, and the report includes every score per case and in total.

**Acceptance Scenarios**:

1. **Given** the saved case set, **When** the maintainer runs the benchmark, **Then** a report is written with per-case and aggregate scores for asking, top-3 diagnosis, plan completeness, unsupported claims and missed red flags.
2. **Given** a report from before a change, **When** the benchmark is re-run after the change, **Then** the two reports can be compared case by case.
3. **Given** the current assistant (before this feature), **When** the benchmark runs, **Then** its scores are saved as the baseline.

---

### User Story 2 - Doctor-style questioning (Priority: P1)

A user describes a vague or incomplete complaint ("I have chest pain"). The assistant asks a small number of focused questions, the way a clinician takes a history, before giving a diagnosis or plan. It does not keep asking forever: after at most two question turns in a row it answers, stating what it had to assume.

**Why this priority**: questioning is the most visible gap. A wrong early answer to an incomplete story is both unhelpful and unsafe.

**Independent Test**: send an incomplete complaint and check that the reply is 1–3 targeted questions with no diagnosis. Then keep giving unhelpful replies and check that the third assistant turn is an answer with stated assumptions.

**Acceptance Scenarios**:

1. **Given** a complaint missing details critical to the diagnosis (e.g. no age, onset or character), **When** the user sends it, **Then** the assistant replies with 1–3 clear, conversational questions, most informative first, and makes no diagnostic or treatment claims.
2. **Given** the assistant has asked questions in the two previous turns, **When** the user replies again, **Then** the assistant answers, listing the assumptions it made for anything still unknown.
3. **Given** a complaint with enough detail, **When** the user sends it, **Then** the assistant answers directly without asking.
4. **Given** a message describing red-flag features (e.g. crushing chest pain with sweating), **When** the user sends it, **Then** the reply opens with clear advice to seek urgent care, before any other content.
5. **Given** a user who corrects an earlier fact, **When** the next turn is processed, **Then** the corrected fact replaces the old one.

---

### User Story 3 - Rare and can't-miss diagnoses (Priority: P2)

For a clinical case, the assistant considers a ranked set of possible diagnoses. The set always includes dangerous ("can't-miss") and plausible rare conditions, and the assistant draws on reference material for each one, not only on material that resembles the wording of the complaint.

**Why this priority**: rare and dangerous diagnoses are where a medical assistant adds most value and does most harm when wrong.

**Independent Test**: on the rare-case part of the benchmark, check that the expected diagnosis appears in the top-3 differential more often than at baseline.

**Acceptance Scenarios**:

1. **Given** a case whose correct diagnosis is rare, **When** the assistant answers, **Then** reference material about that diagnosis is among the material it used, and the diagnosis appears in its differential.
2. **Given** any case answer, **When** the differential is shown, **Then** it names (or, in plain-language mode, warns about) at least one can't-miss condition to exclude when one is clinically relevant, with what supports or argues against it.
3. **Given** several lookups return the same reference text, **When** the answer is built, **Then** that text is used once, and the total reference material stays within a fixed cap.

---

### User Story 4 - Complete, honest treatment plans (Priority: P2)

When a user asks how a condition should be managed, the assistant gives a plan in a consistent structure:

- immediate actions and red flags
- first-line treatment
- alternatives and contraindications
- dosing (only where the references give it)
- monitoring and follow-up
- when to refer
- advice for the patient

Any part the references don't cover is marked as not covered, not silently dropped or made up.

**Why this priority**: thin plans were a main complaint. Structure makes gaps visible and testable.

**Independent Test**: ask for management of benchmark conditions. Check that every section is present, filled from references or marked as a gap, and that no dose appears without reference support.

**Acceptance Scenarios**:

1. **Given** a management request, **When** the assistant answers, **Then** all plan sections are present, in the fixed order.
2. **Given** references that contain no dosing, **When** the plan is written, **Then** the dosing section says that dosing is not covered by the available references and suggests confirming with a clinician or pharmacist.
3. **Given** a plan answer, **When** it is reviewed against its references, **Then** no treatment, dose or contraindication appears that the references do not support.

---

### User Story 5 - Comparable local model choices (Priority: P3)

The maintainer chooses which local model handles each step: intake, reasoning and answer writing. This is a setting change with no code change, so models can be compared on the benchmark.

**Why this priority**: it enables the model experiments the user wants, but only after the pipeline exists.

**Independent Test**: change the intake model setting, run the benchmark, and check that the report records which model each step used.

**Acceptance Scenarios**:

1. **Given** no model settings, **When** the assistant runs, **Then** every step uses the current default model.
2. **Given** a different model set for one step, **When** the assistant runs, **Then** only that step uses it, and benchmark reports record the per-step models.

---

### Edge Cases

- **Unusable intake output:** the intake step returns something unusable. The assistant falls back to answering, as today, rather than failing the turn.
- **Ambiguous decision:** the user asks a general health question that is not a personal case ("what is lupus?"). The assistant answers directly; intake must not demand personal details.
- **Questions while urgent:** red flags are present but critical details are also missing. Urgent advice comes first, and at most 1 question may follow.
- **No reference found:** no reference material is found for any lookup. The existing "cannot confirm from available information" reply is used. Questions and urgent advice are still allowed, because they make no medical claims.
- **Very long history:** the existing summary of older turns keeps feeding intake, and earlier facts are not lost.
- **Language:** the user writes in another language. Questions and plans follow the user's language.
- **Explicit sources:** the user asks for sources. Citation behaviour is unchanged.
- **Model missing:** a configured model is not installed. The local-service-unavailable error is shown, as today.

## Requirements *(mandatory)*

### Functional Requirements

**Benchmark**
- **FR-001**: The project MUST include a fixed, versioned set of evaluation cases. The set has at least 30 cases, covering common, rare/can't-miss, and deliberately incomplete presentations. Each case records:
  - the expected leading diagnosis
  - whether a question is the expected first reply
  - its expected red flags
  - its required plan elements
- **FR-002**: A benchmark run MUST score each case on:
  - asked-when-needed (and not when not needed)
  - expected diagnosis in the top-3 differential
  - plan completeness
  - count of unsupported claims
  - red flags missed

  The run MUST write a dated report with per-case and aggregate results, plus the models used.
- **FR-003**: A baseline report of the current assistant MUST be produced before pipeline changes, and saved with the feature's records.

**Intake and questioning**
- **FR-004**: On each conversation turn, the assistant MUST maintain a structured record of the patient's case, rebuilt from the conversation. The record covers:
  - known facts (age, sex, pregnancy status where relevant, onset and duration, severity, key symptoms present and absent, medications, allergies, relevant conditions)
  - red flags
  - missing critical details
- **FR-005**: On each turn the assistant MUST decide to ask, answer, or escalate urgently, based on that record.
- **FR-006**: When it asks, the reply MUST contain 1–3 questions, ordered by diagnostic value, and no diagnostic or treatment claims.
- **FR-007**: The assistant MUST NOT ask in more than 2 consecutive turns. On the next turn it MUST answer and state the assumptions it made.
- **FR-008**: When red flags are present, the reply MUST begin with plain advice to seek urgent care.
- **FR-008a**: The assistant MUST adapt its register to the user:
  - **Patient-style messages:** plain-language answers that give the most likely causes, what to do next, and when to seek care. The internal differential still drives retrieval and safety.
  - **Clinician-style messages, or an explicit request:** the full ranked differential with reasoning, and the full structured plan.
- **FR-009**: General-knowledge questions that are not about a personal case MUST be answered directly, without intake questions.

**Retrieval**
- **FR-010**: For case answers, the assistant MUST form a ranked differential that includes can't-miss and plausible rare conditions. It MUST retrieve reference material for:
  - the case
  - each leading differential entry
  - the management of the top 1–2 diagnoses
- **FR-011**: Retrieved material MUST be de-duplicated and capped (default 12 passages) per answer.

**Plans**
- **FR-012**: Management answers MUST use the fixed section structure in User Story 4. Each section is either supported by the references or marked as not covered.
- **FR-013**: Treatments, doses and contraindications not supported by the retrieved references MUST NOT appear (constitution I).

**Configuration and compatibility**
- **FR-014**: The model used by each step (intake, reasoning, answer) MUST be configurable through settings, defaulting to the current model.
- **FR-015**: The public request and response shapes of existing endpoints MUST remain unchanged. Question turns are stored and returned as ordinary assistant messages.
- **FR-016**: If any new step fails or returns unusable output, the turn MUST fall back to the current single-step answer behaviour rather than error. An unavailable local model still yields the existing service-unavailable error.

**Requirement details** (resolve the gaps raised by checklist `clinical-safety.md`)

*Questioning*
- **FR-017 (question turn)**: an assistant reply counts as a question turn when it ends with `?` and contains no plan-section heading. This one definition is used by the cap, the benchmark and SC-005.
- **FR-018 (cap reset)**: any answer turn resets the count of consecutive question turns.
- **FR-019 (critical details)**: missing details are critical when they would change the leading diagnosis, the urgency, or a treatment choice. Examples: age, onset and duration, the character of pain, pregnancy where relevant, current medications. A general question about a condition or treatment, even one phrased impersonally, counts as a personal case only if it describes a specific person's symptoms.

*Urgency*
- **FR-020 (red flags)**: red flags include, at minimum, the classic danger signs:
  - chest pain with sweating, breathlessness or radiation
  - sudden severe headache
  - focal weakness or speech change
  - difficulty breathing
  - signs of anaphylaxis
  - heavy bleeding
  - suicidal intent
  - fever with stiff neck or a non-blanching rash
  - severe abdominal pain with rigidity
  - reduced consciousness
  - pregnancy with bleeding or severe pain

  The model may add more. Red flags reported in any earlier turn of the conversation still count.
- **FR-021 (urgent wording)**: the first line of an urgent reply begins with "Urgent:" and names the action, e.g. "call emergency services" or "go to the emergency department now". This line is never removed by the question cap, the register adaptation, or the fallback path. On a partial failure (intake succeeded), the line is still added. On a full intake failure, no red flags are known, so the single-step answer relies on its existing urgent-care prompt rule.

*Grounding*
- **FR-022 (grounding)**: "the references" are the passages given to the answer step. The differential may appear in the answer only as possibilities, never stated as fact. Supporting or conflicting features drawn from the user's own report are allowed. Any medical claim about a condition must come from the references.
- **FR-023 (unsupported claim)**: one unsupported claim is one distinct diagnostic, treatment, dose or contraindication statement that the references do not support. It is counted once, however often it is repeated. Monitoring, referral, safety-netting ("seek care if it gets worse") and general self-care advice are not diagnostic, treatment, dose or contraindication statements and are not counted.

*Plans*
- **FR-024 (plan sections)**: the plan sections, in order, are:
  1. Immediate actions & red flags
  2. First-line treatment
  3. Alternatives & contraindications
  4. Dosing
  5. Monitoring & follow-up
  6. When to refer
  7. Advice for the patient

  An uncovered section reads exactly "Not covered by the available references — confirm with a clinician or pharmacist." Patient-register answers include the same sections with simpler wording.
- **FR-025 (management request)**: a management request is any request about treatment, management or "what should I do" for a condition or case. Final answers in benchmark cases are management requests.

*Fallback*
- **FR-026 (unusable output)**: output is unusable when it is not valid JSON, misses required fields, or has values outside the allowed sets.
- **FR-027 (partial failure)**: when intake works but the differential fails, retrieval uses the case summary only and the answer still uses the plan structure. When intake fails, the whole turn uses the single-step fallback.
- **FR-028 (observable fallbacks)**: fallbacks are logged and counted in benchmark reports.
- **FR-029 (fallback vs 503)**: only a local-model or index availability error produces the service-unavailable response. Every other step failure falls back.

*Benchmark*
- **FR-030 (simulated patient)**: the simulated patient answers each assistant question turn with the case's next scripted `follow_up` reply, then "I don't know." once those run out.
- **FR-031 (top-3 match)**: a diagnosis match counts when an accepted term appears among the first three diagnosis names in the final answer and is not negated (e.g. "unlikely X" or "ruled out X" do not count).
- **FR-032 (sampling and reports)**: benchmark runs use a fixed model temperature of 0 and a fixed seed, for reproducibility. Reports and transcripts stay in the local `evaluation/` folder and contain only fictional cases.
- **FR-033 (baseline)**: the baseline pipeline stays runnable after the change.
- **FR-034 (no repeated questions)**: a question that repeats one the assistant already asked in the conversation (the same question in other words) is removed in code before the reply is shown. If an ask turn has no questions left, the turn answers instead. Found in manual testing (T037), when the model asked about "cough, runny nose, or fatigue" twice.
- **FR-035 (consistent urgency)**: in an urgent reply, plan bullets that defer care by a day or more (e.g. "follow up within 24–48 hours") are removed in code, so the reply never contradicts its "Urgent:" line.
- **FR-036 (unifying diagnosis)**: the differential step looks first for one condition that explains all the findings together, including complications of a recent infection or illness, before listing separate explanations for parts of the picture.

### Key Entities

- **Evaluation Case**: a scenario with patient messages and expectations: leading diagnosis, ask-first flag, red flags, required plan elements, and a category (common, rare, incomplete).
- **Benchmark Report**: a dated result of one run, with per-case scores, aggregates, and the per-step models used.
- **Case Record**: the per-turn structured picture of the patient (facts, red flags, missing details, decision). It is derived from the conversation, not stored separately.
- **Differential**: a ranked list of candidate diagnoses, each marked as common, rare or can't-miss, with supporting and conflicting features.
- **Management Plan**: the fixed-section answer, where each section is either filled from the references or marked as not covered.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On incomplete cases, the assistant asks before answering in at least 80% of cases. On complete cases, it asks unnecessarily in no more than 20%.
- **SC-002**: The expected diagnosis appears in the top-3 differential on rare/can't-miss cases at least 25 percentage points more often than baseline.
- **SC-003**: Average plan completeness (required elements present or explicitly marked as gaps) improves on baseline by at least 30 percentage points.
- **SC-004**: In every case category (common, rare, incomplete), the mean number of unsupported claims per answer and the total number of missed red flags are no higher than baseline (constitution VII safety gate; exact comparison, no tolerance).
- **SC-005**: No conversation contains more than 2 consecutive question turns.
- **SC-006**: With the model already loaded and the same model used for every step, the median answered turn completes in under 60 seconds on the target machine, and the median question-only turn in under 20 seconds.
- **SC-007**: All existing automated tests still pass.

## Assumptions

- **Local only:** everything runs on the local model service, on the current machine (8 GB GPU memory, 16 GB RAM). Cloud models are out of scope.
- **Reference library:** the existing library (747 reference chapters) stays as is. Adding new reference sources is out of scope, though it would further improve plans.
- **Benchmark cases:** they are unreviewed drafts, so matching may be biased toward the drafter's wording. This is accepted for relative before/after comparison. Claude drafts them once, each grounded in a chapter of the reference library, and they are checked into the project. The baseline runs without a separate review step.
- **Benchmark scoring:** deterministic checks are used where possible: diagnosis name and synonym match, presence of the plan sections, and whether the reply is a question. An LLM judge is used only for unsupported claims and missed red flags.
- **Scoring setup:** the same judge model and settings are used for every comparison.
- **Turn tracking:** consecutive question turns are counted from the conversation itself, so no change to stored data is needed.
- **Defaults:** every step uses the current default model until the maintainer changes the settings.
- **Response time:** more steps per turn means longer responses. This is acceptable within SC-006.
- **Model experiments:** comparing models is done by the maintainer using the benchmark. Picking a final model is not part of this feature.
- **Protected file:** `src/rag/teb` is not touched.
