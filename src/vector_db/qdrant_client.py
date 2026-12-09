import threading
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models
from config.settings import EMBEDDING_DIMENSION, QDRANT_COLLECTION, QDRANT_PATH

# Local mode loads the whole collection into memory and locks the storage folder when
# opened, so a process keeps one client. The lock also serializes queries because the
# local client is not documented as thread-safe and FastAPI runs handlers in a thread pool.
QUERY_LOCK = threading.RLock()
_shared_client: QdrantClient | None = None


class VectorIndexUnavailableError(RuntimeError):
	"""Raised when the local index cannot be opened, e.g. another process holds its lock."""


def get_qdrant_client(path: Path | None = None) -> QdrantClient:
	"""Open a new client on Qdrant's local on-disk database (caller must close it)."""
	return QdrantClient(path=str(path or QDRANT_PATH))


def get_shared_client() -> QdrantClient:
	"""Return this process's long-lived client, opening it on first use."""
	global _shared_client
	with QUERY_LOCK:
		if _shared_client is None:
			try:
				_shared_client = get_qdrant_client()
			except RuntimeError as exc:
				# Left unset so the next request retries once the other process exits.
				raise VectorIndexUnavailableError(str(exc)) from exc
		return _shared_client


def close_shared_client() -> None:
	"""Close the long-lived client, e.g. on application shutdown."""
	global _shared_client
	with QUERY_LOCK:
		if _shared_client is not None:
			_shared_client.close()
			_shared_client = None


def ensure_collection(client: QdrantClient) -> None:
	"""Create the DMD collection if it does not exist."""
	if not client.collection_exists(QDRANT_COLLECTION):
		client.create_collection(
			collection_name=QDRANT_COLLECTION,
			vectors_config=models.VectorParams(
				size=EMBEDDING_DIMENSION,
				distance=models.Distance.COSINE,
			),
		)
