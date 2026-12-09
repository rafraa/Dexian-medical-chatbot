# Data Model: Codebase Hardening

## Conversation (SQLite `conversations`)

| Field | Type | Notes |
|-------|------|-------|
| id | TEXT PK | uuid4 |
| title | TEXT | ≤ 72 chars + "…" when auto-generated |
| title_is_auto | INTEGER (0/1) | **NEW**, default 1; added by migration if missing |
| created_at / updated_at | TEXT | ISO-8601 UTC |
| context_summary | TEXT | rolling summary |
| summarized_through_message_id | INTEGER | last message folded into summary |

Title rules: created with no title, blank title, or "New chat" → `title_is_auto = 1`, title
"New chat". The first exchange in an auto chat sets the title from the question. An edit of the
first user message in an auto chat regenerates it. Explicit titles never change.

## Message (SQLite `messages`): unchanged

## ConversationContext (in-memory, `src/conversations/context.py`)

Frozen dataclass replacing the untyped dict:

| Field | Type |
|-------|------|
| summary | str |
| history | list[ChatMessage] (`{role, content}`) |
| older_messages | list[ChatMessage] |
| summarized_through_message_id | int |

## Store write result

`append_exchange` / `replace_exchange` return
`{"conversation": {id, title, created_at, updated_at}, "user_message": …, "assistant_message": …}`,
so routes no longer re-read the conversation.

## ParsedDocument pages (ingestion)

Unchanged shape: `{"text", "page", "source", **metadata}`, now produced from a single
read/parse per file.

## Indexed chunk (Qdrant payload): unchanged

Re-indexing deletes prior points with an equal `source` before upserting the new ones.
