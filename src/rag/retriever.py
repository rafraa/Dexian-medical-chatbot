from pathlib import PureWindowsPath
from typing import NotRequired, TypedDict

from src.vector_db.indexer import search_chunks


class GuidelinePassage(TypedDict):
	text: str
	source: str
	page: int
	jurisdiction: str
	score: float
	title: NotRequired[str]
	publisher: NotRequired[str]
	publication_year: NotRequired[str]
	document_type: NotRequired[str]
	source_type: NotRequired[str]
	guideline_status: NotRequired[str]


def retrieve_guidelines(
	question: str,
	limit: int = 5,
	jurisdiction: str | None = None,
) -> list[GuidelinePassage]:
	"""Retrieve source passages with the provenance needed for citations."""
	results = search_chunks(question, limit=limit, jurisdiction=jurisdiction)
	passages: list[GuidelinePassage] = []
	for result in results:
		payload = result.get("payload")
		if not isinstance(payload, dict):
			raise RuntimeError("A retrieved guideline has an invalid payload.")

		text = payload.get("text")
		source = payload.get("source")
		page = payload.get("page")
		result_jurisdiction = payload.get("jurisdiction")
		score = result.get("score")
		if (
			not isinstance(text, str)
			or not text.strip()
			or not isinstance(source, str)
			or type(page) is not int
			or not isinstance(result_jurisdiction, str)
			or not isinstance(score, (int, float))
		):
			raise RuntimeError("A retrieved guideline is missing citation metadata.")

		passages.append(
			{
				"text": text,
				"source": source,
				"page": page,
				"jurisdiction": result_jurisdiction,
				"score": float(score),
				"title": str(payload.get("title") or PureWindowsPath(source).name),
				"publisher": str(payload.get("publisher") or ""),
				"publication_year": str(payload.get("publication_year") or ""),
				"document_type": str(payload.get("document_type") or ""),
				"source_type": str(payload.get("source_type") or "unknown"),
				"guideline_status": str(payload.get("guideline_status") or "not_verified"),
			}
		)
	return passages

CASE_SUMMARY_LIMIT = 4
DIAGNOSIS_LIMIT = 2
MANAGEMENT_LIMIT = 3
MAX_DIAGNOSIS_QUERIES = 4
MAX_MANAGEMENT_QUERIES = 2


def retrieve_for_case(
	summary: str,
	diagnosis_names: list[str],
	cap: int,
) -> list[GuidelinePassage]:
	"""Search for the case, each leading diagnosis and its management; dedupe and cap.

	Rare diagnoses are reached by name rather than by similarity to the symptom story.
	"""
	queries: list[tuple[str, int]] = [(summary, CASE_SUMMARY_LIMIT)]
	queries.extend(
		(name, DIAGNOSIS_LIMIT) for name in diagnosis_names[:MAX_DIAGNOSIS_QUERIES]
	)
	queries.extend(
		(f"{name} treatment management", MANAGEMENT_LIMIT)
		for name in diagnosis_names[:MAX_MANAGEMENT_QUERIES]
	)
	# Round-robin across queries so every diagnosis and the management searches keep their
	# best passages under the cap (scores from different queries are not comparable).
	per_query = [
		retrieve_guidelines(query, limit=limit) for query, limit in queries if query.strip()
	]
	selected: list[GuidelinePassage] = []
	seen: set[tuple[str, int, str]] = set()
	for rank in range(max((len(results) for results in per_query), default=0)):
		for results in per_query:
			if rank >= len(results) or len(selected) >= cap:
				continue
			passage = results[rank]
			key = (passage["source"], passage["page"], passage["text"])
			if key not in seen:
				seen.add(key)
				selected.append(passage)
	return selected
