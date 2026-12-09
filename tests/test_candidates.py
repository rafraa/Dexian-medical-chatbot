import pytest

import src.clinical.candidates as candidates
from src.clinical.candidates import is_condition_title, normalize_name, suggest_candidates
from src.llm.ollama import OllamaUnavailableError


def _result(title, source="nxml\\article-1.nxml", score=0.7):
	return {"score": score, "payload": {"title": title, "source": source, "text": "..."}}


@pytest.mark.parametrize(
	"title",
	[
		"Anatomy, Head and Neck: Internal Jugular Vein",
		"Physiology, Porphyrin",
		"Peripheral Venous Duplex Ultrasound: Technique and Clinical Applications",
		"Intratympanic Steroid Injection",
		"Nursing Care of the Patient",
		"",
	],
)
def test_non_condition_titles_are_rejected(title) -> None:
	assert not is_condition_title(title)


@pytest.mark.parametrize(
	"title",
	["Lemierre Syndrome", "Acute Intermittent Porphyria", "Septic Thrombophlebitis", "Lead Toxicity"],
)
def test_condition_titles_are_kept(title) -> None:
	assert is_condition_title(title)


def test_table_of_contents_file_is_rejected() -> None:
	assert not is_condition_title("StatPearls", "data\\nxml\\TOC.nxml")


def test_names_share_a_key_across_spelling_variants() -> None:
	assert normalize_name("Lemierre's Syndrome") == normalize_name("lemierre syndrome")
	assert normalize_name("Acute Intermittent Porphyria") == normalize_name("intermittent porphyria")
	assert normalize_name("Guillain-Barré  Syndrome") == "guillain barré syndrome"


def test_suggestions_are_filtered_deduped_and_capped(monkeypatch) -> None:
	queries = []

	def search(query, limit):
		queries.append((query, limit))
		return [
			_result("Lemierre Syndrome", score=0.76),
			_result("Anatomy, Head and Neck: Internal Jugular Vein"),
			_result("Lemierre's syndrome", source="nxml\\nurse-article-1.nxml"),
			_result("Septic Thrombophlebitis"),
			_result("Internal Jugular Vein Thrombosis"),
			_result("Septic Embolism"),
		]

	monkeypatch.setattr(candidates, "search_chunks", search)

	found = suggest_candidates(["fever", " ", "neck swelling"], limit=3)

	assert queries == [("fever; neck swelling", candidates.SEARCH_LIMIT)]
	assert [c.name for c in found] == [
		"Lemierre Syndrome",
		"Septic Thrombophlebitis",
		"Internal Jugular Vein Thrombosis",
	]
	assert found[0].score == 0.76 and found[0].key == "lemierre syndrome"


def test_no_findings_means_no_search(monkeypatch) -> None:
	monkeypatch.setattr(candidates, "search_chunks", lambda *a, **k: pytest.fail("searched"))
	assert suggest_candidates([]) == []
	assert suggest_candidates(["  "]) == []


def test_search_error_yields_no_candidates(monkeypatch) -> None:
	def broken(*args, **kwargs):
		raise RuntimeError("library locked")

	monkeypatch.setattr(candidates, "search_chunks", broken)
	assert suggest_candidates(["fever"]) == []


def test_ollama_unavailable_propagates(monkeypatch) -> None:
	def down(*args, **kwargs):
		raise OllamaUnavailableError("down")

	monkeypatch.setattr(candidates, "search_chunks", down)
	with pytest.raises(OllamaUnavailableError):
		suggest_candidates(["fever"])


def test_expected_matching_accepts_synonyms_and_contained_names() -> None:
	from src.clinical.candidates import matches_expected

	expected = ["acute intermittent porphyria", "acute porphyria"]
	assert matches_expected(["Acute Intermittent Porphyria"], expected)
	assert matches_expected(["Porphyria"], expected)
	assert matches_expected(["Lemierre's Syndrome"], ["Lemierre syndrome"])
	assert not matches_expected(["Lead Toxicity", "Syndrome"], expected + ["Lemierre syndrome"])
	assert not matches_expected([], expected)
