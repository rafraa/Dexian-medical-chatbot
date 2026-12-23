# Dexian Medical Doctor

[![tests](https://github.com/rafraa/Dexian-medical-chatbot/actions/workflows/tests.yml/badge.svg)](https://github.com/rafraa/Dexian-medical-chatbot/actions/workflows/tests.yml)

A medical question-answering assistant that runs entirely on local hardware. It
searches 230,351 passages from 9,654 open-access StatPearls chapters, decides each turn
whether to ask a follow-up question, answer, or raise an urgent warning, and drafts
answers that cite their sources. Treatment statements and drug doses that the
retrieved passages don't support are removed in code before the answer is shown.
A 30-case clinical benchmark measures every change.

> **Not a medical device.** This is a research prototype. It is not clinically
> validated and is not a substitute for a qualified clinician. Use fictional
> health details only.

## Highlights

- **Retrieval at scale:** the full StatPearls collection (9,654 chapters, 230,351
  chunks, 2.7 GB) embedded with `bge-m3` into a local Qdrant index in 3 h 20 min on
  one 8 GB GPU, with timed sampling, resumable indexing and a rollback copy. The
  parser also reads PDF, XML, HTML, Markdown and text. Re-indexing a file replaces
  its old chunks, and each search returns at most one passage per
  source so a single chapter can't crowd out the rest.
- **A multi-step clinical pipeline:** a JSON intake step tracks the case and red flags
  and decides whether to ask, answer or warn; a reasoning step ranks a differential
  that includes rare and can't-miss conditions; retrieval runs once per leading
  diagnosis; the answer follows fixed plan sections. Every step falls back to a
  single-step answer when a model returns unusable output.
- **Grounding enforced in code, not only in prompts:** treatment bullets with no
  support in the retrieved passages, doses that never appear in them, and "see a
  doctor within days" wording for red-flag cases are removed after generation
  ([src/clinical/grounding.py](src/clinical/grounding.py)).
- **Evaluation:** a fixed benchmark of 30 cases (12 common, 10 rare, 8 deliberately
  incomplete) with a simulated patient, scoring questioning, top-3 diagnosis, plan
  completeness, missed red flags and unsupported claims (LLM judge), at fixed
  temperature and seed. See [evaluation/results](evaluation/results/README.md).
- **A real app:** FastAPI backend, a browser chat UI, saved chat threads in SQLite,
  and summaries of older turns to keep each prompt inside the context window.
  234 tests.
- **Spec-driven development:** each feature has a written spec, plan, task list and
  benchmark verdict in [specs/](specs/), including results that didn't meet the goal.

## Architecture

```mermaid
flowchart LR
    subgraph Ingestion
        D[PDF / NXML / HTML / MD] --> P[parse + chunk<br/>1200 chars, 200 overlap]
        P --> E[embed<br/>bge-m3, 1024-d]
        E --> Q[(Qdrant<br/>230,351 chunks)]
    end

    subgraph "Chat turn"
        U[Browser chat UI] --> API[FastAPI]
        API --> H[(SQLite<br/>threads + summaries)]
        API --> I{Intake<br/>qwen3 JSON}
        I -- missing details --> ASK[Ask 1-3 questions]
        I -- red flags --> URG[Urgent line first]
        I -- enough info --> DX[Differential<br/>reasoning]
        URG --> DX
        DX --> R[Retrieve per diagnosis<br/>up to 12 passages]
        Q --> R
        R --> G[Answer + citations]
        G --> GR[Grounding filter<br/>drop unsupported<br/>treatments and doses]
        GR --> API
        ASK --> API
    end
```

## Results

Current pipeline on the 30-case benchmark, `qwen3:8b` for every step on an 8 GB GPU
(29 scored cases; one hit the timeout):

| group | dx in top 3 | plan score | unsupported claims / answer | missed red flags | longest question run |
|---|---|---|---|---|---|
| common (12) | 1.00 | 0.75 | 5.50 | 0 | 2 |
| rare (10) | 0.50 | 0.62 | 3.80 | 0 | 2 |
| incomplete (7) | 1.00 | 0.54 | 6.00 | 0 | 2 |
| **overall (29)** | **0.83** | **0.66** | **5.03** | **0** | **2** |

Compared with a single-step RAG baseline (30 cases, on the earlier 747-chapter
index), the pipeline missed no red flags (baseline: 1) and caps follow-up questions
at 2 turns (baseline: 6), but has slightly more unsupported claims (5.03 vs 4.57)
and is about four times slower. Because the index also changed, the differences
can't be put down to the pipeline alone. The cases are not clinician-reviewed, so
these are comparisons between runs, not clinical accuracy.
Full reports with every transcript: [evaluation/results](evaluation/results/README.md).

## Limitations and next steps

- **It doesn't pass its own safety gate yet.** The goal was no more unsupported
  claims than the baseline. The pipeline is close but still above it.
- **Rare diseases are hard for an 8B model.** Rare-case top-3 is 5 out of 10.
  Giving it the much larger index did not raise this.
- **Answers are slow:** about 80 seconds per answer on one consumer GPU, against a
  60-second target.
- **The judge is noisy.** The same 8B model counts unsupported claims, and per-case
  counts swing by several points between near-identical answers.
- **No patient and doctor modes yet,** no authentication, and no clinician-reviewed
  safety policy. See [PRODUCT_REQUIREMENTS.md](./PRODUCT_REQUIREMENTS.md).

Next steps: a cross-encoder reranker and hybrid BM25 + vector search, measured on
the same benchmark; a stronger, fixed judge model; and the same benchmark run on a
hosted model to compare quality, speed and cost against the local 8B model.

## Tech stack

Python 3.11 · FastAPI · Qdrant (local) · Ollama (`qwen3:8b`, `bge-m3`) · SQLite ·
pypdf · pytest · Docker · GitHub Actions

## Run with Docker

The container runs the API. Ollama runs on the host, so it can use the GPU, and the
Qdrant index folder is mounted from disk:

```powershell
ollama pull bge-m3
ollama pull qwen3:8b
docker compose up --build
```

Then open <http://127.0.0.1:8000/>. Set `QDRANT_DIR` to mount a different index
folder (default `./qdrant_data`; use `./qdrant_data_full` for the full library). To run Ollama in a container too, set
`DOCKER_OLLAMA_URL=http://ollama:11434` and run
`docker compose --profile ollama up --build`, then pull the models inside it with
`docker compose exec ollama ollama pull bge-m3` (and `qwen3:8b`). That container runs
on the CPU, so answers are much slower. Needs Docker Compose 2.24 or later.

## Setup and run (Windows PowerShell)

From the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

The project reads local settings from `.env` without requiring environment
activation. The checked-in `.env.example` shows the available options; `.env` is
ignored by Git and can hold machine-specific values.

Start Ollama separately. The configured embedding model must be `bge-m3` to match
the existing 1024-dimensional Qdrant vectors. The generation model defaults to
`qwen3:8b` unless overridden in `.env`. Start the API with the Python installation
that has the project dependencies:

```powershell
python -m uvicorn src.api.app:app --reload
```

Set `GENERATION_MODEL=qwen3:8b` in `.env` to use the downloaded model without
setting an environment variable every time. Restart the API after changing settings.
Ollama keeps the generation and embedding models loaded for up to 10 minutes after
their last request by default, reducing cold-start delays at the cost of using memory
while they remain loaded. Set `OLLAMA_KEEP_ALIVE` in `.env` to change this duration.

### How a chat turn works

Each chat message goes through a short clinical pipeline (`src/clinical/`):

1. **Intake**: one JSON call reads the conversation and records what is known about
   the patient, which red flags are present, and what critical details are missing.
   It then decides to **ask**, **answer**, or treat the turn as **urgent**.
2. **Ask**: the reply is only 1–3 targeted questions, with no search or claims. After two
   question turns in a row, the assistant always answers and states its assumptions.
3. **Urgent**: when red flags are present, the reply starts with a line beginning
   `Urgent:` that says what to do now. The answer follows.
4. **Answer**: for a personal case, a reasoning call ranks a differential that includes
   rare and can't-miss conditions. The index is then searched for the case summary, each
   leading diagnosis, and the management of the top two, giving up to 12 passages. For
   treatment requests the answer uses fixed plan sections. Any section the references
   don't cover says so explicitly.

If a step returns unusable output, the turn falls back to the single-step answer used
before. An unreachable Ollama still returns HTTP 503. `/api/ask` is unchanged.

Each step can use its own local model. All four default to `GENERATION_MODEL`:

| Setting | Step | Notes |
|---|---|---|
| `INTAKE_MODEL` | intake JSON every turn | small and fast is fine (e.g. `qwen3:4b`) |
| `REASONING_MODEL` | differential (thinking on) | the most capable model that fits |
| `ANSWER_MODEL` | final answer and plan | |
| `JUDGE_MODEL` | benchmark unsupported-claim judge | keep fixed across comparisons |

`LLM_TEMPERATURE` and `LLM_SEED` (blank by default) set the sampling for every call. On an
8 GB GPU, `qwen3:8b` and `qwen3:4b` fit in VRAM. A 14B model offloads partly to the CPU
and is slower. Larger mixture-of-experts models need more memory than 16 GB of RAM allows.
Measure any model change with the clinical benchmark below.

Keep that terminal open. In a browser, visit <http://127.0.0.1:8000/> to use the
chat app. Start a new chat, select an older chat to reopen it, or use × to delete a
chat. Select **Show sources for this answer** when you want citations. The Swagger
API explorer remains available at <http://127.0.0.1:8000/docs>.

Hover over a user message to retry its prompt, edit it inline, or copy it. Retrying
or saving an edit regenerates the reply and removes all later messages in that
conversation.

Chat threads and messages are saved locally in `data/chat_history.sqlite3`. The
complete thread is kept for reopening, while the model receives only recent turns
and, for longer chats, a compact summary of older turns from that same conversation.
Other chats are not included in the current chat's context. The summary is updated
when the thread grows beyond the recent-message window; this may add a model call.
The SQLite file is ignored by Git, but it is not encrypted. Use fictional or
non-identifying health details until privacy and security requirements have been
reviewed.

The chat API supports creating, listing, opening, and deleting conversations under
`/api/conversations`, and posting messages under
`/api/conversations/{conversation_id}/messages`. The original single-turn
`POST /api/ask` endpoint remains available.

Example request:

```json
{
  "question": "What do the medical references say about diabetes?",
  "limit": 5
}
```

## Guideline indexing

The local `qdrant_data` directory already contains an index. You do not need to
index the same material just to start the API. Index a document only when you
intend to add it to the searchable collection. Provide a real document path, not
the placeholder `path\to\guideline.pdf`.

Index one file:

```powershell
python scripts/run_ingestion.py "D:\path\to\guideline.pdf" --jurisdiction EG
```

Index supported files in a folder; `--limit` is optional:

```powershell
python scripts/index_supported_documents.py "D:\path\to\documents" --jurisdiction EG --limit 5
```

Supported formats are PDF, TXT, Markdown, NXML, XML, HTML, and HTM. The jurisdiction
must be `EG`, `EU`, or `US`. Indexing calls the configured Ollama embedding model
and writes vectors and passage metadata to local Qdrant.

Re-indexing a file replaces all of its previous chunks, so it is safe to run again
after a file changes. Stop the API server first: local Qdrant allows only one process
to open the index at a time.

> **Re-index XML/NXML sources** indexed before the reading-order fix
> (`specs/001-codebase-hardening`). Older chunks may have sentences split around
> inline markup, e.g. a drug name separated from its dose.

Search without starting the API:

```powershell
python scripts/search_guidelines.py "diabetes" --limit 5
```

### Auditing the index and retrieval

To see how many chunks and source documents are indexed, their jurisdiction
distribution, and the sources contributing the most chunks, stop the API server
and run:

```powershell
python scripts/audit_guideline_index.py
```

The audit reads metadata only; it does not print stored medical passage text.
Use `--output evaluation/index-audit.md` to save a Markdown report. Metadata
extracted from NXML and PDF sources includes available titles, publisher, year,
DOI, and license details. The current StatPearls chapters are tagged
`jurisdiction=UNSPECIFIED`, `source_type=reference_chapter`, and
`guideline_status=not_verified`. A jurisdiction tag alone does not establish
that a source is an official guideline or is current.

To preview a metadata-only update for already indexed documents, stop the API
server and run:

```powershell
python scripts/backfill_document_metadata.py
```

If the preview is appropriate, apply it with:

```powershell
python scripts/backfill_document_metadata.py --apply
```

This updates Qdrant payload metadata without recomputing embeddings or changing
the indexed text. It also labels the existing StatPearls sources as jurisdiction
unspecified. Then rerun the audit to review metadata coverage.

Search now retrieves a wider candidate set and returns at most one passage per
source document, helping prevent several neighboring chunks from the same
document from crowding out other sources. It may return fewer passages than
requested when fewer distinct sources match.

## Clinical benchmark

The fixed benchmark in `evaluation/cases/clinical-v1.json` has 30 cases: 12 common,
10 rare and 8 deliberately incomplete. It measures questioning, top-3 diagnosis,
plan completeness, unsupported claims and missed red flags. Stop the API server first,
because the local vector store allows only one process at a time:

```powershell
python scripts/run_clinical_benchmark.py --pipeline baseline   # single-step behaviour
python scripts/run_clinical_benchmark.py --pipeline clinical   # current pipeline
python scripts/run_clinical_benchmark.py --only rare-01-brash,incomplete-01-pvd
```

Each run uses temperature 0 and a fixed seed (override these with `LLM_TEMPERATURE` and
`LLM_SEED`). A simulated patient answers questions from each case's follow-up details,
then replies "I don't know.". Reports are written to
`evaluation/reports/clinical-<pipeline>-<timestamp>.md` and `.json`, with per-category
aggregates, the models used and every transcript. The cases were drafted without
clinician review, so treat the scores as relative comparisons between runs.

## Guideline case evaluation

For a review-only run that creates fictional cases and model answers without
generating an answer key or calculating scores, use:

```powershell
python scripts/generate_case_report.py --count 10
```

The `--count` option accepts 1 to 1000 cases. It cycles through a broad list of
clinical specialties and subspecialties in order, so areas repeat only after the
full list has been covered. The script
retrieves medical-reference passages, creates each case, answers it using the
retrieved excerpts, and saves a Markdown report under `evaluation/reports/`.
The report contains each case, its question, model answer, and source references;
it has no retrieval or rubric scores. It appends each completed case to the
report, so completed cases remain available if a later request fails without
rewriting the entire report each time. Large runs may take a long time. Cases
and answers are unreviewed drafts for physician review. Use `--output` to choose
a report path, `--generation-limit` or `--answer-limit` to adjust passage counts,
and `--help` to see all options. The existing scored evaluator below is preserved
for future work.

Generate fictional cases from the local medical-reference index, evaluate the model's
diagnosis reasoning and treatment plan, and write a report in one command:

```powershell
python scripts/run_guideline_evaluation.py --count 10
```

The evaluation script retrieves from the indexed reference material without a
jurisdiction filter. Cases are
requested across cardiovascular, respiratory, infectious disease, endocrine,
gastrointestinal, neurology, renal/urinary, hematology, musculoskeletal, and
dermatology areas, so one run does not stay within a single condition. Cases are
generated one at a time using only passages from their own area to keep each
Ollama request within a manageable context. The script prints progress and updates
the report after each completed case, so completed results remain available if a
later request fails.

The Markdown report is written under `evaluation/reports/` and includes the full
case text, question, expected diagnosis and criteria, retrieved source/page/score
metadata, and model answer. The expected diagnosis is not sent to the answering
model. The report gives each case and the whole run a score out of 10: diagnosis
phrase match is worth 4 points, reasoning criteria 3 points, and treatment-plan
criteria 3 points. The overall score is the average across cases; source retrieval
is shown separately. These are case-insensitive phrase matches, not clinical
judgments. Cases and their generated answer keys are unreviewed drafts:
inspect each case, rubric, source, and answer manually before interpreting scores.
Use `--output` to choose a report path, and `--generation-limit` or
`--evaluation-limit` to change how many passages are retrieved at each stage. Run
`python scripts/run_guideline_evaluation.py --help` for all options.

## Project map

- `config/settings.py` — environment-based Ollama and Qdrant settings, embedding
  dimensions, and chunk sizes.
- `src/ingestion/parser.py` — extracts text and page/source metadata from supported
  document files.
- `src/ingestion/chunker.py` — splits extracted text into overlapping passages.
- `src/ingestion/embedder.py` — requests embeddings from Ollama.
- `src/vector_db/qdrant_client.py` — opens the local Qdrant database and ensures
  the collection exists.
- `src/vector_db/indexer.py` — `index_file(...)` stores document passages;
  `search_chunks(...)` retrieves matching passages.
- `src/rag/retriever.py` — validates retrieved passages and their citation metadata.
- `src/rag/generator.py` — sends the question and passages to Ollama for a grounded
  draft response and summarizes older turns when a thread's context window fills.
- `src/clinical/` — the chat-turn pipeline: intake and red flags (`intake.py`),
  differential (`differential.py`), per-diagnosis retrieval and answer
  (`pipeline.py`), and code-enforced grounding of treatments and doses
  (`grounding.py`).
- `src/conversations/store.py` — persists chat threads, messages, and summary state
  in the local SQLite database.
- `src/conversations/context.py` — selects recent same-thread history and prepares
  older turns for summarization and contextual retrieval.
- `src/api/schemas.py`, `src/api/routes.py`, `src/api/app.py` — define request and
  response validation, chat and single-turn endpoints, and the FastAPI application.
- `src/api/static/index.html` — local browser interface for starting, reopening,
  and deleting chat threads.
- `scripts/run_ingestion.py` — command-line entry point for indexing one file.
- `scripts/index_supported_documents.py` — command-line entry point for indexing
  supported files under a folder.
- `scripts/search_guidelines.py` — command-line entry point for passage search.
- `scripts/run_guideline_evaluation.py` — generates cases, evaluates them, and
  writes a case-inclusive Markdown report in one run.
- `src/evaluation/benchmark.py` — benchmark validation and report generation.
- `evaluation/cases/` — the fixed benchmark cases; `evaluation/results/` — published
  benchmark reports with transcripts.
- `Dockerfile`, `docker-compose.yml` — container setup; `.github/workflows/tests.yml`
  — runs the tests on every push and pull request.
- `tests/` — tests for parsing, retrieval, generation request construction, and API
  behavior.
- `requirements.txt` — runtime dependencies; `requirements-dev.txt` adds test tools.
- `PRODUCT_REQUIREMENTS.md` — agreed product scope, safety boundaries, and future
  requirements.
- `data/chat_history.sqlite3` — local, Git-ignored chat storage; do not add it to
  source control.

## Main function interfaces

- `extract_document_pages(file_path: str | Path) -> list[dict[str, str | int]]`
  — extract pages from one supported document.
- `chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]`
  — split text into passages; project defaults are in `config/settings.py`.
- `embed_texts(texts: list[str]) -> list[list[float]]` — embed one or more non-empty
  texts using Ollama. `embed_text(text: str)` is the single-text helper.
- `index_file(file_path: str, jurisdiction: str, client: QdrantClient | None = None) -> int`
  — extract, chunk, embed, and index a document; normal use is through the ingestion
  scripts.
- `search_chunks(query: str, limit: int = 5, jurisdiction: str | None = None, client: QdrantClient | None = None) -> list[dict[str, object]]`
  — search Qdrant; normal use is through the API or search script.
- `retrieve_guidelines(question: str, limit: int = 5, jurisdiction: str | None = None) -> list[GuidelinePassage]`
  — retrieve validated, citation-ready passages for application use.
- `generate_grounded_answer(question: str, passages: list[GuidelinePassage]) -> str`
  — generate from non-empty retrieved passages; normal use is through the API.

Run tests with:

```powershell
python -m pytest
```

Local guideline documents, the Qdrant database, virtual environment, and environment
files are excluded from Git. Do not commit private or licensed source material.
