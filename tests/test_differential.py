import json

import pytest

import src.clinical.differential as differential
import src.llm.ollama as ollama
from src.clinical.intake import parse_case_record

RECORD = parse_case_record(
	{
		"query_type": "personal_case",
		"register": "clinician",
		"facts": {"age": "30"},
		"positives": ["fever"],
		"negatives": [],
		"red_flags": [],
		"missing_critical": [],
		"decision": "answer",
		"questions": [],
		"summary": "30-year-old with fever.",
	},
	0,
)


def _entry(name, kind="common"):
	return {"name": name, "kind": kind, "supporting": ["fever"], "conflicting": []}


def test_valid_json_becomes_entries(monkeypatch) -> None:
	calls = []

	def fake_chat(messages, **kwargs):
		calls.append(kwargs)
		return json.dumps(
			{"differential": [_entry("Influenza"), _entry("Meningitis", "cant_miss"), _entry("Q fever", "rare")]}
		)

	monkeypatch.setattr(ollama, "chat", fake_chat)
	monkeypatch.setattr(differential.settings, "REASONING_MODEL", "reasoner")

	entries = differential.build_differential(RECORD).entries

	assert [entry.name for entry in entries] == ["Influenza", "Meningitis", "Q fever"]
	assert entries[1].kind == "cant_miss"
	assert calls[0]["model"] == "reasoner"
	assert calls[0]["think"] is True
	assert calls[0]["response_format"] == differential.DIFFERENTIAL_SCHEMA


@pytest.mark.parametrize(
	"reply",
	[
		"not json",
		json.dumps({"differential": [_entry("A"), _entry("B"), _entry("C", "likely")]}),
		json.dumps({"differential": [_entry("A"), _entry("B")]}),
		json.dumps({"candidates": []}),
	],
)
def test_unusable_output_yields_empty(monkeypatch, reply) -> None:
	monkeypatch.setattr(ollama, "chat", lambda *a, **k: reply)
	assert differential.build_differential(RECORD).entries == []


def test_entries_are_capped_at_six() -> None:
	data = {"differential": [_entry(f"D{index}") for index in range(8)]}
	assert len(differential.parse_differential(data)) == 6


def test_unavailable_propagates(monkeypatch) -> None:
	def unavailable(*args, **kwargs):
		raise ollama.OllamaUnavailableError("down")

	monkeypatch.setattr(ollama, "chat", unavailable)
	with pytest.raises(ollama.OllamaUnavailableError):
		differential.build_differential(RECORD)


def test_prompt_asks_for_a_unifying_diagnosis_first() -> None:
	from src.clinical.differential import DIFFERENTIAL_PROMPT

	assert "explains all the findings together" in DIFFERENTIAL_PROMPT
	assert "complication of a recent infection" in DIFFERENTIAL_PROMPT


# ---------------------------------------------------------------- 004 library candidates


from src.clinical.candidates import LibraryCandidate, normalize_name  # noqa: E402
from src.clinical.differential import DifferentialEntry, rank_by_coverage  # noqa: E402

FINDINGS = [
	"severe abdominal pain with normal imaging",
	"red-brown urine",
	"tachycardia",
	"proximal muscle weakness",
	"hyponatremia (Na 128)",
	"vomiting",
]
CASE = parse_case_record(
	{
		"query_type": "personal_case",
		"register": "patient",
		"facts": {"age": "26"},
		"positives": ["abdominal pain"],
		"negatives": [],
		"clinical_findings": FINDINGS,
		"red_flags": [],
		"missing_critical": [],
		"decision": "answer",
		"questions": [],
		"summary": "26-year-old woman with abdominal pain.",
	},
	0,
)


def _candidate(name):
	return LibraryCandidate(name, normalize_name(name), f"nxml/{name}.nxml", 0.7)


def _marked(name, explains, contradicts=(), kind="common"):
	return {"name": name, "kind": kind, "explains": list(explains), "contradicts": list(contradicts), "conflicting": []}


def _reply(entries, rejected=()):
	return json.dumps({"differential": entries, "rejected": list(rejected)})


def test_request_lists_numbered_findings_and_candidates() -> None:
	text = differential.differential_request(CASE, [_candidate("Acute Intermittent Porphyria")])
	assert "F1. severe abdominal pain with normal imaging" in text
	assert "F6. vomiting" in text
	assert "Library-suggested candidates" in text
	assert "- Acute Intermittent Porphyria" in text


def test_request_omits_candidate_block_without_candidates() -> None:
	assert "Library-suggested" not in differential.differential_request(CASE, [])


def test_unifying_diagnosis_ranks_first_from_marks(monkeypatch) -> None:
	reply = _reply(
		[
			_marked("Prerenal azotemia", [2, 3]),
			_marked("Hemolytic anemia", [2]),
			_marked("Acute intermittent porphyria", [1, 2, 3, 4, 5, 6], kind="rare"),
		]
	)
	monkeypatch.setattr(ollama, "chat", lambda *a, **k: reply)
	monkeypatch.setattr(differential.settings, "COVERAGE_RANKING", True)
	candidates = [_candidate("Acute Intermittent Porphyria"), _candidate("Lead Toxicity")]

	result = differential.build_differential(CASE, candidates)

	assert [entry.name for entry in result.entries] == [
		"Acute intermittent porphyria",
		"Prerenal azotemia",
		"Hemolytic anemia",
	]
	top = result.entries[0]
	assert top.source == "library" and result.entries[1].source == "model"
	assert top.supporting == FINDINGS
	assert result.rejected == ["Lead Toxicity"]
	assert result.library_candidates == candidates


def test_contradiction_breaks_ties_and_order_breaks_full_ties() -> None:
	entries = [
		DifferentialEntry("A", "common", [], [], explains=(1, 2), contradicts=(3,)),
		DifferentialEntry("B", "common", [], [], explains=(1, 2)),
		DifferentialEntry("C", "common", [], [], explains=(4, 5)),
		DifferentialEntry("D", "common", [], [], explains=(1, 2, 3, 4, 5, 6)),
	]
	assert [entry.name for entry in rank_by_coverage(entries)] == ["D", "B", "C", "A"]


def test_without_marks_the_model_order_is_kept() -> None:
	entries = [DifferentialEntry(name, "common", [], []) for name in ("Z", "Y", "X")]
	assert rank_by_coverage(entries) == entries


def test_invalid_numbers_are_dropped_and_overlap_counts_as_contradiction() -> None:
	data = {
		"differential": [
			_marked("A", [1, 1, 99, 0, True, "2", 3], [3]),
			_marked("B", [2]),
			_marked("C", []),
		]
	}
	entries = differential.parse_differential(data, FINDINGS)
	first = next(entry for entry in entries if entry.name == "A")
	assert first.explains == (1,)
	assert first.contradicts == (3,)
	assert first.supporting == [FINDINGS[0]]
	assert first.conflicting == [FINDINGS[2]]


def test_duplicate_spellings_are_considered_once() -> None:
	data = {"differential": [_marked("Lemierre syndrome", [1]), _marked("Lemierre's Syndrome", [1, 2]), _marked("B", [2]), _marked("C", [3])]}
	names = [entry.name for entry in differential.parse_differential(data, FINDINGS)]
	assert names.count("Lemierre syndrome") == 1 and "Lemierre's Syndrome" not in names


def test_unmentioned_candidate_counts_as_rejected_and_ranked_name_wins(monkeypatch) -> None:
	reply = _reply(
		[_marked("Lead toxicity", [1]), _marked("B", [2]), _marked("C", [3])],
		rejected=["Lead Toxicity"],
	)
	monkeypatch.setattr(ollama, "chat", lambda *a, **k: reply)
	candidates = [_candidate("Lead Toxicity"), _candidate("Wilson Disease")]

	result = differential.build_differential(CASE, candidates)

	assert "Lead toxicity" in [entry.name for entry in result.entries]
	assert result.rejected == ["Wilson Disease"]


def test_failed_call_keeps_the_offered_candidates(monkeypatch) -> None:
	monkeypatch.setattr(ollama, "chat", lambda *a, **k: "not json")
	candidates = [_candidate("Lemierre Syndrome")]
	result = differential.build_differential(CASE, candidates)
	assert result.entries == [] and result.library_candidates == candidates


def test_prompt_leaves_ranking_to_code() -> None:
	assert "rank it first" not in differential.DIFFERENTIAL_PROMPT
	assert "computed from your marks" in differential.DIFFERENTIAL_PROMPT


def test_coverage_ranking_off_keeps_model_order_and_asks_model_to_rank(monkeypatch) -> None:
	reply = _reply([_marked("Prerenal azotemia", [2]), _marked("Hemolytic anemia", [2]), _marked("AIP", [1, 2, 3, 4])])
	prompts = []

	def chat(messages, **kwargs):
		prompts.append(messages[0]["content"])
		return reply

	monkeypatch.setattr(ollama, "chat", chat)
	monkeypatch.setattr(differential.settings, "COVERAGE_RANKING", False)

	result = differential.build_differential(CASE)

	assert [entry.name for entry in result.entries] == ["Prerenal azotemia", "Hemolytic anemia", "AIP"]
	assert differential.MODEL_RANKING in prompts[0]
	assert differential.CODE_RANKING not in prompts[0]


def test_experimental_flags_default_off(monkeypatch) -> None:
	import importlib

	import config.settings as settings_module

	monkeypatch.delenv("LIBRARY_CANDIDATES", raising=False)
	monkeypatch.delenv("COVERAGE_RANKING", raising=False)
	reloaded = importlib.reload(settings_module)
	assert reloaded.LIBRARY_CANDIDATES is False and reloaded.COVERAGE_RANKING is False
