# Feature Specification: Full StatPearls Reference Library

**Feature Branch**: `003-full-statpearls-index`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Expand the reference library from the current 747 StatPearls chapters to the full StatPearls collection (NCBI Bookshelf bulk archive statpearls_NBK430685.tar.gz, about 9,000 chapters; licence checked on download: CC BY-NC-ND 4.0), so the clinical pipeline has management, treatment and rare-disease coverage (e.g. Lemierre syndrome is currently missing). Requirements: index the full set without duplicating the chapters already indexed; keep a backup of the current index and be able to roll back; measure embedding time on a small timed sample before the full run and warn before GPU-heavy steps; keep everything local; never touch src/rag/teb. Success is measured on the existing fixed clinical benchmark (evaluation/cases/clinical-v1.json): plan completeness and rare-case top-3 must improve and unsupported claims and missed red flags must not get worse versus the current index (constitution VII). Also a retrieval spot-check: a Lemierre query returns the Lemierre chapter."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Answers draw on the whole reference collection (Priority: P1)

The user describes a case whose condition is not covered by the current 747-chapter library (for example Lemierre syndrome). The assistant's answer is now supported by passages from that condition's own reference chapter, including its treatment and management content, instead of marking most plan sections "Not covered".

**Why this priority**: Missing coverage was the main cause of thin plans and missed rare diagnoses in manual testing and in the 002 benchmark. This is the reason for the feature.

**Independent Test**: After the library is expanded, a search for a condition missing from the old library returns passages from that condition's chapter.

**Acceptance Scenarios**:

1. **Given** the expanded library, **When** the user searches for "Lemierre syndrome septic thrombophlebitis internal jugular vein", **Then** at least one of the top 5 passages comes from the Lemierre syndrome chapter.
2. **Given** the expanded library, **When** the same chapter is present in both the old library and the new collection, **Then** it appears once in search results, not twice.

---

### User Story 2 - Safe, reversible library change (Priority: P1)

The user's existing library keeps working until the new one is ready, and the user can return to it if the new library makes answers worse.

**Why this priority**: The library is the base of every answer. A failed or harmful change must not leave the assistant broken.

**Independent Test**: Restore the backup, then confirm the chunk and source counts match the pre-change library (21,144 chunks, 747 sources).

**Acceptance Scenarios**:

1. **Given** a library change is about to start, **When** it starts, **Then** a complete copy of the current library already exists and its location is reported.
2. **Given** the expanded library performs worse on the safety gate, **When** the user asks to roll back, **Then** the previous library is restored with the same counts as before.
3. **Given** the change is interrupted part-way, **When** it is restarted, **Then** it continues without duplicating already-added chunks.

---

### User Story 3 - Know the cost before the GPU is busy (Priority: P2)

Before the long, GPU-heavy indexing step, the user sees how long it will take, measured on a small timed sample, and decides when to start it.

**Why this priority**: The user games on the same GPU, and asked for a warning before any GPU-heavy work.

**Independent Test**: Run only the timed sample, then check that the reported estimate is given for the full run.

**Acceptance Scenarios**:

1. **Given** the collection is downloaded, **When** the timed sample runs, **Then** the user sees the sample size, how long it took, and the estimated time for the full run.
2. **Given** the full indexing step is running, **When** the user checks on it, **Then** progress is visible (chapters done out of total, and the estimated time left).

---

### User Story 4 - Measured effect on answer quality (Priority: P2)

The user sees whether the bigger library actually improved the assistant, using the same fixed benchmark and the same pipeline before and after the change.

**Why this priority**: Constitution VII requires measured, comparable before/after results for any change to answer quality.

**Independent Test**: Compare the two benchmark reports. They use the same cases, code and settings, and differ only in the library.

**Acceptance Scenarios**:

1. **Given** the two benchmark runs, **When** they are compared, **Then** plan completeness, rare-case top-3, unsupported claims and missed red flags are reported per category, together with the safety-gate verdict.

---

### Edge Cases

- **Download problems**: the archive download is interrupted or corrupted. It is resumed or re-downloaded, and its size is checked before extraction.
- **Unreadable chapters**: some chapters in the archive have no usable text, or are not in the expected format. They are skipped and counted in the report, and the rest of the run continues.
- **Duplicates**: a chapter exists in both the old library and the archive, possibly in a newer version. It is indexed once. The archive version replaces the old one, so the newest version wins.
- **Disk or memory**: the disk fills up or memory runs low during indexing. The run stops cleanly with a clear message, and the backup remains intact.
- **Other process**: the assistant server is running while indexing starts. The user is told to stop it first, because only one process can use the library at a time.
- **Bigger library, worse retrieval**: the larger library returns less relevant passages for some benchmark cases. This is recorded per case, so that rolling back is an informed choice.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST obtain the full StatPearls collection from NCBI Bookshelf's public bulk archive and verify the downloaded size matches the published size before using it.
- **FR-002**: The system MUST make a complete backup of the current library before changing it, and report the backup location and its chunk and source counts.
- **FR-003**: The system MUST provide a rollback that restores the backed-up library exactly (same chunk and source counts).
- **FR-004**: Each StatPearls chapter MUST be represented once in the expanded library. A chapter already present is replaced by the archive version, not added a second time.
- **FR-005**: Chapters the system cannot read MUST be skipped and listed in a run report, with the count of skipped chapters.
- **FR-006**: Indexing MUST be resumable. A restarted run MUST NOT duplicate chunks added before the interruption.
- **FR-007**: Before full indexing, the system MUST run a timed sample, at least 50 chapters by default, and report the sample size, its duration and the estimated duration of the full run.
- **FR-008**: The full indexing step MUST NOT start without the user's explicit go-ahead after they have seen the estimate (GPU warning rule).
- **FR-009**: Full indexing MUST show progress: chapters done out of total, elapsed time and estimated time left.
- **FR-010**: Each indexed passage MUST keep its source metadata (chapter title, publisher, licence and source file), so answers can cite it as they do today.
- **FR-011**: All processing MUST stay on the local machine. The only network access is the archive download.
- **FR-012**: The feature MUST NOT modify `src/rag/teb`.
- **FR-013**: The clinical benchmark MUST be run twice with identical code, cases and settings: once on the current library ("before") and once on the expanded library ("after"). Both runs are recorded in the feature's benchmark document.
- **FR-014**: The retrieval spot-check (User Story 1, scenario 1) MUST be run and recorded.

### Key Entities

- **Reference collection archive**: the downloaded bulk file. Attributes: source URL, published size, download date.
- **Chapter**: one StatPearls article. Attributes: identifier, title, licence, source file. It is the unit for duplicate detection.
- **Library backup**: a full copy of the library before the change. Attributes: location, creation time, chunk count, source count.
- **Indexing run report**: chapters found, indexed, replaced and skipped, chunk totals, duration, and sample timing and estimate.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The expanded library contains at least 90% of the chapters in the archive that have readable text, with no chapter represented twice.
- **SC-002**: The Lemierre spot-check returns a passage from the Lemierre syndrome chapter within the top 5 results.
- **SC-003**: On the fixed benchmark, average plan completeness is higher after than before.
- **SC-004**: On the fixed benchmark, rare-case top-3 diagnosis accuracy is no lower after than before.
- **SC-005**: Safety gate (constitution VII): in every case category, the mean unsupported claims per answer (FR-023 counting, 002 spec) and the missed red flags are no higher after than before.
- **SC-006**: Rolling back restores the previous library to exactly 21,144 chunks and 747 sources.
- **SC-007**: The time estimate from the timed sample is within 30% of the actual full indexing time.

## Assumptions

- **Download**: the NCBI archive (`statpearls_NBK430685.tar.gz`, about 2.07 GB, last modified 2026-11-29) is a public bulk download. Its chapters are licensed CC BY-NC-ND 4.0 (non-commercial, no derivatives): fine for this personal, local tool, but a constraint if it is ever distributed or sold. The chapters use the same NXML format as the 747 already indexed.
- **Duplicate detection**: the existing chapters came from the same StatPearls collection, so they can be matched by file name or article identifier.
- **Embedding settings**: the embedding model and chunking stay as they are today (bge-m3, current chunk size), so old and new passages are comparable.
- **Comparing against iteration 2**: the 002 clinical pipeline's latest code (T035 iteration 2) is the fixed code for both benchmark runs. Iteration 2 has not been benchmarked on the current library yet, so the "before" run doubles as the 002 T035 iteration-2 measurement.
- **Resources**: the library is expected to grow roughly 10×, to about 200,000–300,000 chunks. That fits in the machine's 16 GB RAM and the free disk space (330 GB at the start).
- **GPU time**: the GPU-heavy steps are the full indexing (estimated by the timed sample) and two benchmark runs (about 70 minutes each). Each is announced before it starts.
- **Not in scope**: other reference sources (DailyMed, Orphanet, guidelines) are left for later features.
