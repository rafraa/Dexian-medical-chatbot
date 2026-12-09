from src.conversations.context import (
	MAX_RECENT_MESSAGES,
	build_retrieval_query,
	prepare_conversation_context,
)
from src.conversations.store import ConversationStore


def test_context_keeps_recent_messages_and_selects_older_messages_for_summary() -> None:
	messages = [
		{"id": index, "role": "user", "content": f"Message {index}"}
		for index in range(1, MAX_RECENT_MESSAGES + 4)
	]

	context = prepare_conversation_context(messages, "", 0)

	assert len(context.history) == MAX_RECENT_MESSAGES
	assert context.history[0]["content"] == "Message 4"
	assert [message["content"] for message in context.older_messages] == [
		"Message 1",
		"Message 2",
		"Message 3",
	]
	assert context.summarized_through_message_id == 3


def test_retrieval_query_includes_only_the_supplied_conversation_context() -> None:
	query = build_retrieval_query(
		"What changed?",
		"Pain started yesterday.",
		[
			{"role": "user", "content": "My left shoulder hurts."},
			{"role": "assistant", "content": "Where is the pain?"},
		],
	)

	assert "Pain started yesterday." in query
	assert "My left shoulder hurts." in query
	assert "What changed?" in query


def test_conversation_store_persists_messages_and_cascades_deletion(tmp_path) -> None:
	path = tmp_path / "nested" / "chats.sqlite3"
	store = ConversationStore(path)
	conversation = store.create_conversation()
	store.append_exchange(
		conversation["id"],
		"My shoulder hurts.",
		"Where exactly?",
		[],
		False,
		"",
		0,
	)

	reopened = ConversationStore(path).get_conversation(conversation["id"])
	assert reopened is not None
	assert reopened["title"] == "My shoulder hurts."
	assert [message["role"] for message in reopened["messages"]] == [
		"user",
		"assistant",
	]
	assert ConversationStore(path).delete_conversation(conversation["id"])
	assert ConversationStore(path).get_conversation(conversation["id"]) is None


def _send(store, conversation_id, question):
	return store.append_exchange(conversation_id, question, "Answer", [], False, "", 0)


def _edit(store, conversation_id, message_id, question):
	return store.replace_exchange(
		conversation_id, message_id, question, "New answer", [], False, "", 0
	)


def test_explicit_title_survives_first_send_and_first_message_edit(tmp_path) -> None:
	store = ConversationStore(tmp_path / "chats.sqlite3")
	conversation = store.create_conversation("Asthma follow-up")

	first = _send(store, conversation["id"], "Is my inhaler dose right?")
	edited = _edit(store, conversation["id"], first["user_message"]["id"], "Edited question")

	assert first["conversation"]["title"] == "Asthma follow-up"
	assert edited["conversation"]["title"] == "Asthma follow-up"
	assert store.get_conversation(conversation["id"])["title"] == "Asthma follow-up"


def test_default_title_follows_first_question_on_send_and_edit(tmp_path) -> None:
	store = ConversationStore(tmp_path / "chats.sqlite3")
	for title in (None, "New chat", "   "):
		conversation = store.create_conversation(title)
		assert conversation["title"] == "New chat"

		first = _send(store, conversation["id"], "Knee pain after running")
		second = _send(store, conversation["id"], "It is worse at night")
		edited = _edit(store, conversation["id"], first["user_message"]["id"], "Ankle pain " + "x" * 80)

		assert first["conversation"]["title"] == "Knee pain after running"
		assert second["conversation"]["title"] == "Knee pain after running"
		assert edited["conversation"]["title"].startswith("Ankle pain")
		assert edited["conversation"]["title"].endswith("…")
		assert len(edited["conversation"]["title"]) <= 73


def test_editing_a_later_message_does_not_retitle(tmp_path) -> None:
	store = ConversationStore(tmp_path / "chats.sqlite3")
	conversation = store.create_conversation()
	_send(store, conversation["id"], "First question")
	second = _send(store, conversation["id"], "Second question")

	edited = _edit(store, conversation["id"], second["user_message"]["id"], "Changed")

	assert edited["conversation"]["title"] == "First question"


def test_existing_database_without_title_flag_is_migrated(tmp_path) -> None:
	import sqlite3

	path = tmp_path / "old.sqlite3"
	with sqlite3.connect(path) as connection:
		connection.executescript(
			"""
			CREATE TABLE conversations (
				id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL,
				updated_at TEXT NOT NULL, context_summary TEXT NOT NULL DEFAULT '',
				summarized_through_message_id INTEGER NOT NULL DEFAULT 0
			);
			INSERT INTO conversations (id, title, created_at, updated_at)
				VALUES ('old', 'New chat', '2026-01-01', '2026-01-01');
			"""
		)
	connection.close()

	store = ConversationStore(path)
	first = _send(store, "old", "Migrated question")

	assert first["conversation"]["title"] == "Migrated question"
