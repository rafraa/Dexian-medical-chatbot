from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient
from qdrant_client.http import models

from config.settings import CHUNK_OVERLAP, CHUNK_SIZE, QDRANT_COLLECTION
from src.ingestion.chunker import chunk_text
from src.ingestion.embedder import embed_texts
from src.ingestion.parser import extract_document_pages
from src.vector_db.qdrant_client import (
	QUERY_LOCK,
	ensure_collection,
	get_qdrant_client,
	get_shared_client,
)

RETRIEVAL_CANDIDATE_MULTIPLIER = 5


def _file_documents(file_path: str, jurisdiction: str) -> list[dict[str, str | int]]:
	"""Parse and chunk one file into index payloads."""
	documents: list[dict[str, str | int]] = []
	for page in extract_document_pages(file_path):
		for chunk_index, text in enumerate(chunk_text(str(page["text"]), CHUNK_SIZE, CHUNK_OVERLAP)):
			documents.append(
				{
					"text": text,
					"source": page["source"],
					"page": page["page"],
					"chunk_index": chunk_index,
					"jurisdiction": jurisdiction.upper(),
					**{
						key: value
						for key, value in page.items()
						if key not in {"text", "source", "page"}
					},
				}
			)
	return documents


def _points(documents: list[dict[str, str | int]], vectors: list[list[float]]) -> list[models.PointStruct]:
	return [
		models.PointStruct(
			id=str(
				uuid5(
					NAMESPACE_URL,
					f"{document['source']}:{document['page']}:{document['chunk_index']}",
				)
			),
			vector=vector,
			payload=document,
		)
		for document, vector in zip(documents, vectors, strict=True)
	]


def index_files(
	file_paths: list[str],
	jurisdiction: str,
	client: QdrantClient,
	*,
	replace_existing: bool = True,
) -> list[int]:
	"""Index several files with one shared embedding pass; returns chunks per file.

	Embedding the chunks of several files together fills Ollama's batches, which is several
	times faster than one small batch per file. replace_existing=False is for building a new,
	empty library: it skips removing each source's previous chunks, a full scan in local
	Qdrant. Point ids are deterministic, so re-indexing a file still overwrites its points.
	"""
	per_file = [_file_documents(file_path, jurisdiction) for file_path in file_paths]
	texts = [str(document["text"]) for documents in per_file for document in documents]
	# Embed before touching the index so a failed run keeps the previous chunks.
	vectors = embed_texts(texts) if texts else []
	counts: list[int] = []
	offset = 0
	for file_path, documents in zip(file_paths, per_file, strict=True):
		if replace_existing:
			_delete_source_chunks(client, str(Path(file_path)))
		if documents:
			ensure_collection(client)
			file_vectors = vectors[offset : offset + len(documents)]
			client.upsert(
				collection_name=QDRANT_COLLECTION,
				points=_points(documents, file_vectors),
				wait=True,
			)
			offset += len(documents)
		counts.append(len(documents))
	return counts


def index_file(
	file_path: str,
	jurisdiction: str,
	client: QdrantClient | None = None,
	*,
	replace_existing: bool = True,
) -> int:
	"""Extract, chunk, embed, and index one supported document."""
	owns_client = client is None
	client = client or get_qdrant_client()
	try:
		return index_files([file_path], jurisdiction, client, replace_existing=replace_existing)[0]
	finally:
		if owns_client:
			client.close()


def _delete_source_chunks(client: QdrantClient, source: str) -> None:
	"""Remove every indexed chunk of a source so re-indexing leaves no stale chunks."""
	if not client.collection_exists(QDRANT_COLLECTION):
		return
	client.delete(
		collection_name=QDRANT_COLLECTION,
		points_selector=models.FilterSelector(
			filter=models.Filter(
				must=[
					models.FieldCondition(
						key="source",
						match=models.MatchValue(value=source),
					)
				]
			)
		),
		wait=True,
	)


def search_chunks(
	query: str,
	limit: int = 5,
	jurisdiction: str | None = None,
	client: QdrantClient | None = None,
) -> list[dict[str, object]]:
	"""Return the closest chunks, preferring one result per source document."""
	if limit <= 0:
		raise ValueError("limit must be positive.")
	client = client if client is not None else get_shared_client()
	with QUERY_LOCK:
		if not client.collection_exists(QDRANT_COLLECTION):
			return []
	query_filter = None
	if jurisdiction:
		query_filter = models.Filter(
			must=[
				models.FieldCondition(
					key="jurisdiction",
					match=models.MatchValue(value=jurisdiction.upper()),
				)
			]
		)
	vector = embed_texts([query])[0]
	with QUERY_LOCK:
		response = client.query_points(
			collection_name=QDRANT_COLLECTION,
			query=vector,
			query_filter=query_filter,
			limit=limit * RETRIEVAL_CANDIDATE_MULTIPLIER,
			with_payload=True,
		)
	results: list[dict[str, object]] = []
	seen_sources: set[str] = set()
	for index, point in enumerate(response.points):
		payload = point.payload or {}
		source = payload.get("source")
		source_key = (
			str(source).replace("/", "\\").casefold()
			if isinstance(source, str) and source.strip()
			else f"__missing_source_{index}"
		)
		if source_key in seen_sources:
			continue
		seen_sources.add(source_key)
		results.append({"score": point.score, "payload": payload})
		if len(results) == limit:
			break
	return results

