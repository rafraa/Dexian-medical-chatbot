import pytest

import src.rag.retriever as retriever


def test_retrieve_guidelines_preserves_provenance(monkeypatch) -> None:
	search_calls = []
	monkeypatch.setattr(
		retriever,
		"search_chunks",
		lambda query, limit, jurisdiction: search_calls.append(
			(query, limit, jurisdiction)
		)
		or [
			{
				"score": 0.88,
				"payload": {
					"text": "Guideline passage",
					"source": "guideline.pdf",
					"page": 3,
					"jurisdiction": "EU",
				},
			}
		],
	)

	passages = retriever.retrieve_guidelines("question", jurisdiction="EU")

	assert passages == [
		{
			"text": "Guideline passage",
			"source": "guideline.pdf",
			"page": 3,
			"jurisdiction": "EU",
			"score": 0.88,
			"title": "guideline.pdf",
			"publisher": "",
			"publication_year": "",
			"document_type": "",
			"source_type": "unknown",
			"guideline_status": "not_verified",
		}
	]
	assert search_calls == [("question", 5, "EU")]


def test_retrieve_guidelines_supports_unfiltered_patient_search(monkeypatch) -> None:
	search_calls = []
	monkeypatch.setattr(
		retriever,
		"search_chunks",
		lambda query, limit, jurisdiction: search_calls.append(
			(query, limit, jurisdiction)
		)
		or [
			{
				"score": 0.8,
				"payload": {
					"text": "Reference excerpt.",
					"source": r"references\chapter.nxml",
					"page": 1,
					"jurisdiction": "UNSPECIFIED",
					"title": "A Reference Chapter",
					"publisher": "StatPearls Publishing",
					"publication_year": "2024",
					"document_type": "book chapter",
					"source_type": "reference_chapter",
					"guideline_status": "not_verified",
				},
			}
		],
	)

	passages = retriever.retrieve_guidelines("question")

	assert search_calls == [("question", 5, None)]
	assert passages[0]["jurisdiction"] == "UNSPECIFIED"
	assert passages[0]["title"] == "A Reference Chapter"
	assert passages[0]["source_type"] == "reference_chapter"
	assert passages[0]["guideline_status"] == "not_verified"


def test_retrieve_guidelines_rejects_missing_citation_metadata(monkeypatch) -> None:
	monkeypatch.setattr(
		retriever,
		"search_chunks",
		lambda *args, **kwargs: [{"score": 0.8, "payload": {"text": "No source"}}],
	)

	with pytest.raises(RuntimeError, match="missing citation metadata"):
		retriever.retrieve_guidelines("question")

@pytest.mark.parametrize(
	"source",
	["guidelines/cardio/heart failure.pdf", r"guidelines\cardio\heart failure.pdf"],
)
def test_fallback_title_is_file_name_for_any_path_style(monkeypatch, source) -> None:
	monkeypatch.setattr(
		retriever,
		"search_chunks",
		lambda *_args, **_kwargs: [
			{
				"score": 0.5,
				"payload": {"text": "Text", "source": source, "page": 1, "jurisdiction": "US"},
			}
		],
	)

	passages = retriever.retrieve_guidelines("question")

	assert passages[0]["title"] == "heart failure.pdf"


def _case_passage(source: str, text: str = "text") -> dict:
	return {"text": text, "source": source, "page": 1, "jurisdiction": "US", "score": 0.5}


def _fake_case_search(monkeypatch, results: dict) -> list:
	calls = []

	def retrieve(query, limit):
		calls.append((query, limit))
		return results.get(query, [])[:limit]

	monkeypatch.setattr(retriever, "retrieve_guidelines", retrieve)
	return calls


def test_retrieve_for_case_issues_summary_name_and_management_queries(monkeypatch) -> None:
	calls = _fake_case_search(monkeypatch, {})
	names = ["A", "B", "C", "D", "E"]

	retriever.retrieve_for_case("case summary", names, 12)

	assert calls == [
		("case summary", retriever.CASE_SUMMARY_LIMIT),
		("A", retriever.DIAGNOSIS_LIMIT),
		("B", retriever.DIAGNOSIS_LIMIT),
		("C", retriever.DIAGNOSIS_LIMIT),
		("D", retriever.DIAGNOSIS_LIMIT),
		("A treatment management", retriever.MANAGEMENT_LIMIT),
		("B treatment management", retriever.MANAGEMENT_LIMIT),
	]


def test_retrieve_for_case_dedupes_and_round_robins(monkeypatch) -> None:
	shared = _case_passage("s.nxml", "shared")
	_fake_case_search(
		monkeypatch,
		{
			"summary": [shared, _case_passage("s2.nxml")],
			"Rare dx": [shared, _case_passage("rare.nxml")],
		},
	)

	passages = retriever.retrieve_for_case("summary", ["Rare dx"], 12)

	assert [passage["source"] for passage in passages] == ["s.nxml", "s2.nxml", "rare.nxml"]


def test_retrieve_for_case_caps_but_keeps_each_query_represented(monkeypatch) -> None:
	_fake_case_search(
		monkeypatch,
		{
			"summary": [_case_passage(f"s{index}.nxml") for index in range(4)],
			"Rare dx": [_case_passage("rare.nxml")],
		},
	)

	passages = retriever.retrieve_for_case("summary", ["Rare dx"], 2)

	assert [passage["source"] for passage in passages] == ["s0.nxml", "rare.nxml"]


def test_retrieve_for_case_empty_differential_is_summary_only(monkeypatch) -> None:
	calls = _fake_case_search(monkeypatch, {"summary": [_case_passage("s.nxml")]})

	passages = retriever.retrieve_for_case("summary", [], 12)

	assert calls == [("summary", retriever.CASE_SUMMARY_LIMIT)]
	assert len(passages) == 1
