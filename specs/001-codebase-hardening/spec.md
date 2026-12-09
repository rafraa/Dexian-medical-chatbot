# Feature Specification: Codebase Hardening (Review Findings)

**Feature Branch**: `001-codebase-hardening`

**Created**: 2026-12-08

**Status**: Draft

**Input**: User description: "Code-quality and correctness hardening of the DMD chatbot, implementing
the review findings: NXML reading-order bug, blank-message bug, resource reuse, duplicate parsing,
duplicated route/Ollama/script logic, title handling, typed context, prompt contradiction, stale
chunks on re-index, platform-neutral paths, thinking-block leakage, script indentation. Retrieval
query redesign is out of scope. The `src/rag/teb` file must not be changed."

## Clarifications

### Session 2026-12-08

- Q: When does a chat count as explicitly named, given the chat page always creates chats with
  the title "New chat"? → A: An omitted title or the default "New chat" means automatic titling;
  any other title is explicit and is never replaced, including when the first message is edited.
  Automatic titles are regenerated when the first message is edited.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Answers built from faithfully ingested text (Priority: P1)

A person asks about a treatment covered by an XML reference article. The excerpt the assistant
relies on reads exactly as in the article: sentences stay whole and in order, so a dose stays next
to the drug it belongs to. Bibliography lists at the end of articles do not appear as excerpts.

**Why this priority**: Scrambled excerpts can pair a drug with the wrong dose or context, which is
the most serious safety risk in a medical-reference assistant.

**Independent Test**: Ingest an XML document containing inline formatting and a reference list;
the extracted text reproduces sentences in original order and omits the reference list.

**Acceptance Scenarios**:

1. **Given** an XML article with `Give <italic>aspirin</italic> 75 mg daily.` followed by another
   paragraph, **When** it is ingested, **Then** the extracted text contains
   "Give aspirin 75 mg daily." before the next paragraph.
2. **Given** an XML article with a back-matter reference list, **When** it is ingested, **Then**
   none of the reference-list entries appear in the extracted text.
3. **Given** a source file already indexed, **When** it is re-indexed after becoming shorter,
   **Then** no chunks from the earlier, longer version remain searchable.

---

### User Story 2 - Consistent input handling and clear failures (Priority: P1)

A person sends a message in a chat. A blank or whitespace-only message is rejected the same way on
every endpoint and is never saved. If the local language model is not running, the person gets a
clear "service unavailable" response instead of a generic server error.

**Why this priority**: Empty messages currently corrupt chat history, and unclear failures make
the local setup hard to troubleshoot.

**Independent Test**: Send whitespace-only text to each question-taking endpoint and confirm a
validation error with nothing stored; stop the model service and confirm a service-unavailable
response.

**Acceptance Scenarios**:

1. **Given** an existing chat, **When** the person sends "   ", **Then** the request is rejected as
   invalid and the chat history is unchanged.
2. **Given** the local model service is unreachable, **When** a question is asked, **Then** the
   response indicates the service is unavailable.
3. **Given** answer citations are enabled, **When** the assistant answers, **Then** its instructions
   consistently ask for source labels (no contradictory instruction to omit them).
4. **Given** the model emits internal reasoning blocks, **When** the answer is returned, **Then**
   those blocks are not shown to the person.

---

### User Story 3 - Responsive chat without redundant work (Priority: P2)

A person has a back-and-forth conversation. Each turn does not reload the whole reference index,
re-create storage, or re-read the entire conversation just to show its title. Bulk ingestion of a
folder does not reload the index once per file.

**Why this priority**: Reloading the full index on every question makes each turn slower as the
library grows, and concurrent requests can collide on the index lock.

**Independent Test**: Count index-open and storage-initialization events across several chat turns
and a multi-file ingestion; each happens once per process.

**Acceptance Scenarios**:

1. **Given** the server is running, **When** five questions are asked, **Then** the reference index
   is opened once, not five times.
2. **Given** a folder of 10 documents, **When** bulk ingestion runs, **Then** the index is opened
   once for the whole run.
3. **Given** any PDF or XML file, **When** it is ingested, **Then** it is read and parsed once.

---

### User Story 4 - Maintainable code for the developer (Priority: P3)

The developer changing how the assistant answers, calls the model, or titles chats edits one place
rather than several copies.

**Why this priority**: Duplicated logic has already drifted (one route validates blank input, the
other does not); consolidation prevents repeats.

**Independent Test**: Each shared behavior (turn handling, model calls, topic list, chat titling,
citation building) is defined once; the full automated test suite passes.

**Acceptance Scenarios**:

1. **Given** a chat created with the title "Asthma follow-up", **When** the person sends and later
   edits their first message, **Then** the title stays "Asthma follow-up".
2. **Given** a chat created with the default title, **When** the person sends their first message
   and later edits it, **Then** the title follows the first question each time.
3. **Given** indexed sources stored on one operating system, **When** citations are displayed,
   **Then** the document name is shown correctly regardless of path separator style.

---

### Edge Cases

- XML file that fails to parse: ingestion skips it with no text, as today.
- XML file whose body is only a reference list: produces no excerpts.
- Long question titles: truncated to 72 characters with an ellipsis, identically for new and
  edited first messages.
- Editing a message in a conversation that was deleted meanwhile: "not found" response.
- Model service returns an answer that is empty after removing reasoning blocks: treated as an
  invalid answer.
- Re-indexing a file that now yields zero chunks: its previous chunks are removed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Ingestion MUST extract XML text in original document order, keeping inline-formatted
  words within their sentence.
- **FR-002**: Ingestion MUST exclude back-matter reference lists from extracted XML text.
- **FR-003**: Ingestion MUST read and parse each source file once per indexing run.
- **FR-004**: Re-indexing a source MUST remove all of that source's previously indexed chunks.
- **FR-005**: Every endpoint accepting a question MUST reject empty or whitespace-only questions
  with a validation error, using one shared rule, and MUST NOT store anything.
- **FR-006**: When the local model service is unreachable, the API MUST respond with a
  service-unavailable status and a readable message.
- **FR-007**: The reference index connection and chat-history storage MUST be initialized once per
  running process and reused.
- **FR-008**: Bulk ingestion MUST use one index connection for all files.
- **FR-009**: Completing a chat turn MUST NOT re-read the whole conversation to report its title and
  update time.
- **FR-010**: Assistant instructions MUST NOT contradict each other about citation labels.
- **FR-011**: Internal reasoning blocks emitted by the model MUST be removed from answers and
  summaries.
- **FR-012**: Automatic chat titling MUST apply only to chats created without a title or with the
  default "New chat"; explicit titles MUST never be replaced, including on first-message edits.
- **FR-013**: Displayed document names MUST be derived correctly from both `/` and `\` paths.
- **FR-014**: Shared behaviors (turn handling, citation building, fallback message, model calls,
  topic areas, case requests, title generation) MUST each be defined in exactly one place.
- **FR-015**: All modules and scripts MUST use the project's tab indentation.
- **FR-016**: The file `src/rag/teb` MUST remain unchanged.
- **FR-017**: Existing API request and response shapes MUST remain compatible with the current
  chat page.

### Key Entities

- **Conversation**: a chat thread with title, whether the title was set explicitly, timestamps,
  and summary state.
- **Message**: a user question or assistant answer with optional citations.
- **Indexed chunk**: a passage of a source document with its source path, page, and metadata.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of sentences in the XML test fixtures are extracted whole and in original order.
- **SC-002**: 0 empty messages can be stored through any endpoint.
- **SC-003**: Across 10 consecutive questions, the reference index is opened exactly once.
- **SC-004**: Bulk ingestion of N files opens the index exactly once.
- **SC-005**: With the model service stopped, 100% of question requests return service-unavailable.
- **SC-006**: Each listed shared behavior has exactly one definition in the codebase.
- **SC-007**: The full automated test suite passes, with at least one new regression test per bug.

## Assumptions

- Retrieval-query redesign (query rewriting) is out of scope; noted for a future feature.
- Existing chat databases must keep working; existing chats are treated as automatically titled
  (matching today's behavior, where first-message edits re-title them).
- Existing indexes are not migrated automatically; users re-index XML sources to benefit from the
  ordering fix.
- Index paths are stored as given; display-name derivation handles both separator styles rather
  than rewriting stored data.
- Single-user local deployment; one server process.
