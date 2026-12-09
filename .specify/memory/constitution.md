<!--
Sync Impact Report
- Version change: 1.0.0 → 1.1.0 (MINOR: one principle added, one materially expanded)
- Modified principles: I. Source-Grounded Medical Safety (expanded: clarifying questions,
  urgent escalation, flagged evidence gaps)
- Added principles: VII. Measured Answer Quality
- Added sections: none (Technology Constraints gains a protected-file rule)
- Removed sections: none
- Templates: plan/spec/tasks templates read this file at runtime; no edits required
- Deferred TODOs: none
-->

# Dexian Medical Doctor (DMD) Constitution

## Core Principles

### I. Source-Grounded Medical Safety

- Answers MUST be grounded in retrieved medical-reference excerpts. The model MUST NOT invent
  treatments, doses, contraindications, or diagnoses absent from those excerpts.
- When no relevant passage is retrieved, the system MUST say so instead of answering.
- Ingestion MUST preserve the source's text fidelity: reading order and content of extracted text
  MUST match the original document. Reordered, merged, or truncated sentences are defects.
- Prompts given to the model MUST be internally consistent; contradictory instructions are defects.
- Clarifying questions and urgent-escalation advice MAY be given without retrieved excerpts, but
  MUST NOT contain unsupported medical claims (diagnoses, treatments, doses).
- When the excerpts do not cover part of a requested plan, the answer MUST flag that gap
  explicitly rather than silently omit it or fill it with unsupported content.

Rationale: a garbled chunk (e.g. a dose separated from its drug) or a contradictory prompt can
produce a confidently wrong medical answer.

### II. Local-First & Private

- All documents, embeddings, models, and chat history MUST stay on the local machine.
- The application MUST NOT call external network services other than the configured local
  Ollama endpoint.
- Secrets and local data stores MUST be excluded from version control.

Rationale: users may enter personal health information.

### III. Validate at the Boundary

- Request validation (including whitespace-only/blank input) MUST be declared once in the API
  schemas, not repeated by hand in individual routes.
- Every route accepting the same kind of input MUST apply the same rules.
- Failures of local dependencies (e.g. Ollama unreachable) MUST map to clear HTTP errors
  (503), not unhandled 500s.

### IV. Efficient Resource Lifecycle

- Expensive long-lived resources (Qdrant local client, conversation store) MUST be created once
  per process and reused, never per request or per file.
- A file MUST be parsed once per ingestion; a request MUST NOT re-read data it already holds.
- Re-indexing a source MUST replace its previous chunks rather than leaving stale ones.

### V. Single Source of Truth

- Shared logic (Ollama HTTP calls, prompts, topic lists, title generation, citation building)
  MUST live in exactly one module and be imported elsewhere.
- Route handlers MUST stay thin; shared turn logic belongs in helpers.
- Structured data passed between layers SHOULD use typed containers (dataclass/TypedDict/
  Pydantic) rather than untyped `dict[str, Any]`.

### VI. Test-Backed Changes (NON-NEGOTIABLE)

- Every bug fix MUST add a regression test that fails before the fix and passes after.
- The full `pytest` suite MUST pass before a change is considered done.
- Tests MUST NOT require a running Ollama or a real Qdrant collection; external calls are mocked.

### VII. Measured Answer Quality

- Changes intended to improve answer quality (prompts, retrieval strategy, model choice, pipeline
  steps) MUST be measured on a fixed, versioned evaluation case set before and after the change.
- The case set MUST include common, rare/"can't-miss", and deliberately incomplete cases, and the
  scores MUST be recorded alongside the feature's spec artifacts.
- A quality change that lowers any safety score (unsupported claims, missed urgent red flags)
  MUST NOT ship, even if other scores improve.

Rationale: model and prompt changes regress silently; without a fixed benchmark, "better" is
anecdotal.

## Technology Constraints

- Python 3.11, tab indentation across all modules and scripts.
- FastAPI for the HTTP API; Pydantic v2 for schemas.
- qdrant-client in local on-disk mode; SQLite for chat history.
- Ollama HTTP API via the standard library (`urllib`); no new runtime dependencies without
  justification in the plan.
- File paths stored in the index SHOULD be platform-neutral.
- Models MUST run locally through Ollama and fit this hardware (8 GB VRAM, 16 GB RAM); separate
  models per pipeline step are allowed via settings.
- `src/rag/teb` is protected: it MUST NOT be modified, moved, or deleted.

## Development Workflow & Quality Gates

- Changes follow the Spec Kit flow: specify → clarify → plan → tasks → analyze → implement.
- Gate before merge: full test suite green; no new duplication of shared logic; constitution
  check in `plan.md` passes or deviations are justified in its Complexity Tracking table.
- Changes that alter ingestion output MUST note that a re-index is required.

## Governance

This constitution supersedes other practices for this repository. Amendments require updating
this file with a Sync Impact Report and a semantic version bump (MAJOR: principle removal or
redefinition; MINOR: new principle or materially expanded guidance; PATCH: wording only).
Every plan MUST include a Constitution Check against these principles; reviews verify compliance.

**Version**: 1.1.0 | **Ratified**: 2026-12-08 | **Last Amended**: 2026-12-08
