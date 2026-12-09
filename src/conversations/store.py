import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

DEFAULT_TITLE = "New chat"
MAX_TITLE_LENGTH = 72


def _timestamp() -> str:
	return datetime.now(timezone.utc).isoformat()


def _make_title(question: str) -> str:
	"""Build an automatic chat title from the first question."""
	normalized = " ".join(question.split())
	if not normalized:
		return DEFAULT_TITLE
	if len(normalized) <= MAX_TITLE_LENGTH:
		return normalized
	return f"{normalized[:MAX_TITLE_LENGTH].rstrip()}…"


class ConversationStore:
	"""Persist local chat threads and their bounded-context summary state."""

	def __init__(self, db_path: str | Path) -> None:
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		with closing(sqlite3.connect(self.db_path, timeout=10)) as connection:
			connection.execute("PRAGMA foreign_keys = ON")
			connection.executescript(
				"""
				CREATE TABLE IF NOT EXISTS conversations (
					id TEXT PRIMARY KEY,
					title TEXT NOT NULL,
					created_at TEXT NOT NULL,
					updated_at TEXT NOT NULL,
					context_summary TEXT NOT NULL DEFAULT '',
					summarized_through_message_id INTEGER NOT NULL DEFAULT 0,
					title_is_auto INTEGER NOT NULL DEFAULT 1
				);
				CREATE TABLE IF NOT EXISTS messages (
					id INTEGER PRIMARY KEY AUTOINCREMENT,
					conversation_id TEXT NOT NULL,
					role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
					content TEXT NOT NULL,
					sources_json TEXT NOT NULL DEFAULT '[]',
					sources_visible INTEGER NOT NULL DEFAULT 0,
					created_at TEXT NOT NULL,
					FOREIGN KEY (conversation_id) REFERENCES conversations(id)
						ON DELETE CASCADE
				);
				CREATE INDEX IF NOT EXISTS messages_conversation_id_id
					ON messages(conversation_id, id);
				"""
			)
			columns = {
				row[1] for row in connection.execute("PRAGMA table_info(conversations)")
			}
			if "title_is_auto" not in columns:
				# Databases created before explicit titles existed: keep their behavior.
				connection.execute(
					"ALTER TABLE conversations "
					"ADD COLUMN title_is_auto INTEGER NOT NULL DEFAULT 1"
				)
			connection.commit()

	def _connect(self) -> sqlite3.Connection:
		connection = sqlite3.connect(self.db_path, timeout=10)
		connection.row_factory = sqlite3.Row
		connection.execute("PRAGMA foreign_keys = ON")
		return connection

	def create_conversation(self, title: str | None = None) -> dict[str, str]:
		cleaned = (title or "").strip()
		title_is_auto = cleaned in {"", DEFAULT_TITLE}
		stored_title = DEFAULT_TITLE if title_is_auto else cleaned
		conversation_id = str(uuid4())
		now = _timestamp()
		with closing(self._connect()) as connection, connection:
			connection.execute(
				"""
				INSERT INTO conversations (id, title, created_at, updated_at, title_is_auto)
				VALUES (?, ?, ?, ?, ?)
				""",
				(conversation_id, stored_title, now, now, int(title_is_auto)),
			)
		return {
			"id": conversation_id,
			"title": stored_title,
			"created_at": now,
			"updated_at": now,
		}

	def list_conversations(self) -> list[dict[str, str]]:
		with closing(self._connect()) as connection:
			rows = connection.execute(
				"""
				SELECT id, title, created_at, updated_at
				FROM conversations
				ORDER BY updated_at DESC, id DESC
				"""
			).fetchall()
		return [dict(row) for row in rows]

	def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
		with closing(self._connect()) as connection:
			conversation = connection.execute(
				"""
				SELECT id, title, created_at, updated_at, context_summary,
					summarized_through_message_id
				FROM conversations WHERE id = ?
				""",
				(conversation_id,),
			).fetchone()
			if conversation is None:
				return None
			messages = connection.execute(
				"""
				SELECT id, role, content, sources_json, sources_visible, created_at
				FROM messages WHERE conversation_id = ? ORDER BY id
				""",
				(conversation_id,),
			).fetchall()

		return {
			**dict(conversation),
			"messages": [self._message_from_row(row) for row in messages],
		}

	def get_context_state(self, conversation_id: str) -> dict[str, Any] | None:
		with closing(self._connect()) as connection:
			conversation = connection.execute(
				"""
				SELECT context_summary, summarized_through_message_id
				FROM conversations WHERE id = ?
				""",
				(conversation_id,),
			).fetchone()
			if conversation is None:
				return None
			messages = connection.execute(
				"""
				SELECT id, role, content FROM messages
				WHERE conversation_id = ? ORDER BY id
				""",
				(conversation_id,),
			).fetchall()
		return {
			"summary": conversation["context_summary"],
			"summarized_through_message_id": conversation[
				"summarized_through_message_id"
			],
			"messages": [dict(row) for row in messages],
		}

	def append_exchange(
		self,
		conversation_id: str,
		question: str,
		answer: str,
		sources: list[dict[str, Any]],
		sources_visible: bool,
		context_summary: str,
		summarized_through_message_id: int,
	) -> dict[str, dict[str, Any]]:
		now = _timestamp()
		with closing(self._connect()) as connection, connection:
			conversation = self._conversation_row(connection, conversation_id)
			if conversation is None:
				raise KeyError(conversation_id)
			is_first_exchange = (
				connection.execute(
					"SELECT 1 FROM messages WHERE conversation_id = ? LIMIT 1",
					(conversation_id,),
				).fetchone()
				is None
			)

			user_cursor = connection.execute(
				"""
				INSERT INTO messages
					(conversation_id, role, content, created_at)
				VALUES (?, 'user', ?, ?)
				""",
				(conversation_id, question, now),
			)
			assistant_id = self._insert_answer(
				connection, conversation_id, answer, sources, sources_visible, now
			)
			title = conversation["title"]
			if conversation["title_is_auto"] and is_first_exchange:
				title = _make_title(question)
			self._update_conversation(
				connection,
				conversation_id,
				title,
				now,
				context_summary,
				summarized_through_message_id,
			)

		return self._exchange_result(
			conversation,
			title,
			now,
			user_message_id=user_cursor.lastrowid,
			user_created_at=now,
			question=question,
			assistant_id=assistant_id,
			answer=answer,
			sources=sources,
			sources_visible=sources_visible,
		)

	def replace_exchange(
		self,
		conversation_id: str,
		message_id: int,
		question: str,
		answer: str,
		sources: list[dict[str, Any]],
		sources_visible: bool,
		context_summary: str,
		summarized_through_message_id: int,
	) -> dict[str, dict[str, Any]]:
		now = _timestamp()
		with closing(self._connect()) as connection, connection:
			conversation = self._conversation_row(connection, conversation_id)
			target = connection.execute(
				"""
				SELECT role, created_at FROM messages
				WHERE id = ? AND conversation_id = ?
				""",
				(message_id, conversation_id),
			).fetchone()
			if conversation is None or target is None or target["role"] != "user":
				raise KeyError(message_id)
			first_message_id = connection.execute(
				"SELECT MIN(id) FROM messages WHERE conversation_id = ?",
				(conversation_id,),
			).fetchone()[0]

			connection.execute(
				"DELETE FROM messages WHERE conversation_id = ? AND id > ?",
				(conversation_id, message_id),
			)
			connection.execute(
				"""
				UPDATE messages
				SET content = ?, sources_json = '[]', sources_visible = 0
				WHERE id = ? AND conversation_id = ?
				""",
				(question, message_id, conversation_id),
			)
			assistant_id = self._insert_answer(
				connection, conversation_id, answer, sources, sources_visible, now
			)
			title = conversation["title"]
			if conversation["title_is_auto"] and message_id == first_message_id:
				title = _make_title(question)
			self._update_conversation(
				connection,
				conversation_id,
				title,
				now,
				context_summary,
				summarized_through_message_id,
			)

		return self._exchange_result(
			conversation,
			title,
			now,
			user_message_id=message_id,
			user_created_at=target["created_at"],
			question=question,
			assistant_id=assistant_id,
			answer=answer,
			sources=sources,
			sources_visible=sources_visible,
		)

	def delete_conversation(self, conversation_id: str) -> bool:
		with closing(self._connect()) as connection, connection:
			cursor = connection.execute(
				"DELETE FROM conversations WHERE id = ?",
				(conversation_id,),
			)
		return cursor.rowcount > 0

	@staticmethod
	def _conversation_row(
		connection: sqlite3.Connection,
		conversation_id: str,
	) -> sqlite3.Row | None:
		return connection.execute(
			"""
			SELECT id, title, title_is_auto, created_at
			FROM conversations WHERE id = ?
			""",
			(conversation_id,),
		).fetchone()

	@staticmethod
	def _insert_answer(
		connection: sqlite3.Connection,
		conversation_id: str,
		answer: str,
		sources: list[dict[str, Any]],
		sources_visible: bool,
		now: str,
	) -> int:
		cursor = connection.execute(
			"""
			INSERT INTO messages
				(conversation_id, role, content, sources_json, sources_visible, created_at)
			VALUES (?, 'assistant', ?, ?, ?, ?)
			""",
			(
				conversation_id,
				answer,
				json.dumps(sources, ensure_ascii=False),
				int(sources_visible),
				now,
			),
		)
		return int(cursor.lastrowid)

	@staticmethod
	def _update_conversation(
		connection: sqlite3.Connection,
		conversation_id: str,
		title: str,
		now: str,
		context_summary: str,
		summarized_through_message_id: int,
	) -> None:
		connection.execute(
			"""
			UPDATE conversations
			SET title = ?, updated_at = ?, context_summary = ?,
				summarized_through_message_id = ?
			WHERE id = ?
			""",
			(
				title,
				now,
				context_summary,
				summarized_through_message_id,
				conversation_id,
			),
		)

	@staticmethod
	def _exchange_result(
		conversation: sqlite3.Row,
		title: str,
		now: str,
		*,
		user_message_id: int,
		user_created_at: str,
		question: str,
		assistant_id: int,
		answer: str,
		sources: list[dict[str, Any]],
		sources_visible: bool,
	) -> dict[str, dict[str, Any]]:
		return {
			"conversation": {
				"id": conversation["id"],
				"title": title,
				"created_at": conversation["created_at"],
				"updated_at": now,
			},
			"user_message": {
				"id": user_message_id,
				"role": "user",
				"content": question,
				"sources": [],
				"sources_visible": False,
				"created_at": user_created_at,
			},
			"assistant_message": {
				"id": assistant_id,
				"role": "assistant",
				"content": answer,
				"sources": sources if sources_visible else [],
				"sources_visible": sources_visible,
				"created_at": now,
			},
		}

	@staticmethod
	def _message_from_row(row: sqlite3.Row) -> dict[str, Any]:
		return {
			"id": row["id"],
			"role": row["role"],
			"content": row["content"],
			"sources": json.loads(row["sources_json"])
			if row["sources_visible"]
			else [],
			"sources_visible": bool(row["sources_visible"]),
			"created_at": row["created_at"],
		}
