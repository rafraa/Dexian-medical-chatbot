# API Contract: Clinical Reasoning Pipeline

No request or response shape changes (FR-015).

| Endpoint | Behaviour change |
|---|---|
| `POST /api/conversations/{id}/messages` | Runs the clinical pipeline. The reply may be 1–3 questions (an ordinary assistant message with `sources: []`), an urgent-first answer, or a register-adapted answer. |
| `POST /api/conversations/{id}/messages/{mid}/edit` | Same pipeline, using the rebuilt context. |
| `POST /api/ask` | Unchanged: stateless single-step grounded answer. It never asks, because there is no conversation to continue. |
| Others | Unchanged. |

Errors: unchanged. 503 for Ollama or index unavailable, 422 for a blank question. A failure inside a new pipeline step that is not an availability error falls back to the single-step answer. It never returns a 500 (FR-016).
