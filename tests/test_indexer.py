from pathlib import Path
from types import SimpleNamespace

import src.vector_db.indexer as indexer


class FakeClient:
	def __init__(self, points):
		self.points = points
		self.query_limit = None
		self.closed = False

	def collection_exists(self, _collection_name):
		return True

	def query_points(self, **kwargs):
		self.query_limit = kwargs["limit"]
		return SimpleNamespace(points=self.points)

	def close(self):
		self.closed = True


def point(score, source):
	return SimpleNamespace(
		score=score,
		payload={"source": source, "text": f"chunk from {source}"},
	)


def test_search_chunks_returns_best_match_per_source(monkeypatch) -> None:
	client = FakeClient(
		[
			point(0.99, "guideline-a.pdf"),
			point(0.97, "guideline-a.pdf"),
			point(0.95, "guideline-b.pdf"),
			point(0.93, "guideline-c.pdf"),
		]
	)
	monkeypatch.setattr(indexer, "embed_texts", lambda _texts: [[0.1, 0.2]])

	results = indexer.search_chunks("query", limit=3, client=client)

	assert [result["payload"]["source"] for result in results] == [
		"guideline-a.pdf",
		"guideline-b.pdf",
		"guideline-c.pdf",
	]
	assert [result["score"] for result in results] == [0.99, 0.95, 0.93]
	assert client.query_limit == 15
	assert not client.closed


def test_search_chunks_normalizes_source_path_case_and_slashes(monkeypatch) -> None:
	client = FakeClient(
		[
			point(0.99, r"C:\Guidelines\Guide.pdf"),
			point(0.97, "c:/guidelines/guide.pdf"),
			point(0.95, r"C:\Guidelines\Other.pdf"),
		]
	)
	monkeypatch.setattr(indexer, "embed_texts", lambda _texts: [[0.1]])

	results = indexer.search_chunks("query", limit=2, client=client)

	assert [result["payload"]["source"] for result in results] == [
		r"C:\Guidelines\Guide.pdf",
		r"C:\Guidelines\Other.pdf",
	]


def test_search_chunks_rejects_non_positive_limit() -> None:
	try:
		indexer.search_chunks("query", limit=0, client=FakeClient([]))
	except ValueError as exc:
		assert "positive" in str(exc)
	else:
		raise AssertionError("Expected a non-positive limit to be rejected.")


class RecordingClient:
	def __init__(self, exists=True):
		self.exists = exists
		self.calls = []

	def collection_exists(self, _name):
		return self.exists

	def create_collection(self, **_kwargs):
		self.calls.append("create")
		self.exists = True

	def delete(self, **kwargs):
		condition = kwargs["points_selector"].filter.must[0]
		self.calls.append(("delete", condition.key, condition.match.value))

	def upsert(self, **kwargs):
		self.calls.append(("upsert", len(kwargs["points"])))

	def close(self):
		self.calls.append("close")


def test_index_file_replaces_previous_chunks_after_embedding(monkeypatch) -> None:
	client = RecordingClient()
	order = []
	monkeypatch.setattr(
		indexer,
		"extract_document_pages",
		lambda path: [{"text": "Short text.", "page": 1, "source": str(Path(path))}],
	)
	monkeypatch.setattr(
		indexer,
		"embed_texts",
		lambda texts: order.append("embed") or [[0.1] for _ in texts],
	)

	count = indexer.index_file("docs/a.pdf", "us", client=client)

	assert count == 1
	assert client.calls == [("delete", "source", str(Path("docs/a.pdf"))), ("upsert", 1)]
	assert order == ["embed"]


def test_fresh_index_file_skips_the_delete_scan(monkeypatch) -> None:
	client = RecordingClient()
	monkeypatch.setattr(
		indexer,
		"extract_document_pages",
		lambda path: [{"text": "Short text.", "page": 1, "source": str(Path(path))}],
	)
	monkeypatch.setattr(indexer, "embed_texts", lambda texts: [[0.1] for _ in texts])

	count = indexer.index_file("docs/a.nxml", "us", client=client, replace_existing=False)

	assert count == 1
	assert client.calls == [("upsert", 1)]


def test_index_file_with_no_chunks_still_removes_old_chunks(monkeypatch) -> None:
	client = RecordingClient()
	monkeypatch.setattr(indexer, "extract_document_pages", lambda path: [])

	count = indexer.index_file("docs/empty.pdf", "us", client=client)

	assert count == 0
	assert client.calls == [("delete", "source", str(Path("docs/empty.pdf")))]


def test_index_file_keeps_old_chunks_when_embedding_fails(monkeypatch) -> None:
	client = RecordingClient()
	monkeypatch.setattr(
		indexer,
		"extract_document_pages",
		lambda path: [{"text": "Text.", "page": 1, "source": path}],
	)

	def fail(_texts):
		raise RuntimeError("Ollama down")

	monkeypatch.setattr(indexer, "embed_texts", fail)

	try:
		indexer.index_file("docs/a.pdf", "us", client=client)
	except RuntimeError:
		pass

	assert client.calls == []


def test_search_without_client_reuses_one_shared_client(monkeypatch) -> None:
	import src.vector_db.qdrant_client as qdrant_module

	created = []

	def make_client():
		client = FakeClient([point(0.9, "a.pdf")])
		created.append(client)
		return client

	monkeypatch.setattr(qdrant_module, "get_qdrant_client", make_client)
	monkeypatch.setattr(qdrant_module, "_shared_client", None)
	monkeypatch.setattr(indexer, "embed_texts", lambda _texts: [[0.1]])

	indexer.search_chunks("first", limit=1)
	indexer.search_chunks("second", limit=1)

	assert len(created) == 1
	assert created[0].closed is False
	qdrant_module.close_shared_client()
	assert created[0].closed is True
	assert qdrant_module._shared_client is None


def test_bulk_indexing_script_opens_one_client_for_all_files(monkeypatch, tmp_path) -> None:
	import scripts.index_supported_documents as script

	for name in ("a.txt", "b.md", "c.nxml"):
		(tmp_path / name).write_text("text", encoding="utf-8")
	clients = []
	indexed = []

	def make_client():
		client = RecordingClient()
		clients.append(client)
		return client

	monkeypatch.setattr(script, "get_qdrant_client", make_client)
	monkeypatch.setattr(
		script,
		"index_files",
		lambda paths, jurisdiction, client, replace_existing: indexed.extend([client] * len(paths))
		or [1] * len(paths),
	)
	monkeypatch.setattr("sys.argv", ["index", str(tmp_path), "--jurisdiction", "US"])

	script.main()

	assert len(clients) == 1
	assert indexed == [clients[0]] * 3
	assert clients[0].calls == ["close"]


def test_index_files_embeds_several_files_together_and_upserts_each(monkeypatch) -> None:
	client = RecordingClient()
	texts = {"a.nxml": "Alpha text.", "b.nxml": "", "c.nxml": "Gamma text."}
	monkeypatch.setattr(
		indexer,
		"extract_document_pages",
		lambda path: [{"text": texts[path], "page": 1, "source": path}] if texts[path] else [],
	)
	embed_calls = []
	monkeypatch.setattr(
		indexer,
		"embed_texts",
		lambda batch: embed_calls.append(list(batch)) or [[float(i)] for i, _ in enumerate(batch)],
	)

	counts = indexer.index_files(["a.nxml", "b.nxml", "c.nxml"], "us", client, replace_existing=False)

	assert counts == [1, 0, 1]
	assert embed_calls == [["Alpha text.", "Gamma text."]]
	assert client.calls == [("upsert", 1), ("upsert", 1)]
