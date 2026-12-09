# API Contract Changes

All request/response JSON shapes are unchanged except where noted.

| Endpoint | Change |
|----------|--------|
| `POST /api/ask` | `question` is trimmed; blank → **422** (schema). Ollama unreachable → **503** |
| `POST /api/conversations` | `title` optional (omitted/blank/"New chat" → automatic title) |
| `POST /api/conversations/{id}/messages` | blank `question` → **422**, nothing stored; Ollama unreachable → **503** |
| `POST /api/conversations/{id}/messages/{mid}/edit` | blank → **422** (now from schema); Ollama unreachable → **503**; explicit titles preserved |

503 body: `{"detail": "The local language model service (Ollama) is unavailable. Start Ollama and try again."}`

Unchanged: `GET /api/conversations`, `GET /api/conversations/{id}`, `DELETE /api/conversations/{id}`, `GET /`.

Any endpoint that searches the index returns **503** when the local index is locked by another
process (e.g. an indexing script): `{"detail": "The local reference index is unavailable, possibly because an indexing script is using it. Try again when indexing has finished."}`
