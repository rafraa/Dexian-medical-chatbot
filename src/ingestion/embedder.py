from config.settings import EMBEDDING_BATCH_SIZE, EMBEDDING_DIMENSION, EMBEDDING_MODEL
from src.llm import ollama



def embed_texts(texts: list[str]) -> list[list[float]]:
	"""Return one Ollama embedding vector for each non-empty text."""
	if not texts or any(not text.strip() for text in texts):
		raise ValueError("Provide at least one non-empty text to embed.")

	all_embeddings: list[list[float]] = []
	for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
		batch = texts[start : start + EMBEDDING_BATCH_SIZE]
		embeddings = ollama.embed(batch)
		if len(embeddings) != len(batch):
			raise RuntimeError("Ollama returned an unexpected number of embeddings.")
		if any(len(vector) != EMBEDDING_DIMENSION for vector in embeddings):
			raise RuntimeError(
				f"Expected {EMBEDDING_DIMENSION}-dimensional embeddings from {EMBEDDING_MODEL}."
			)
		all_embeddings.extend(embeddings)
	return all_embeddings


def embed_text(text: str) -> list[float]:
	"""Embed one query or document chunk."""
	return embed_texts([text])[0]
