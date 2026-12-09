import pytest

import src.clinical.pipeline as pipeline
from src.clinical.candidates import LibraryCandidate
from src.clinical.differential import DifferentialEntry, DifferentialResult
from src.clinical.intake import is_question_turn, parse_case_record
from src.conversations.context import ConversationContext
from src.llm.ollama import OllamaUnavailableError

PASSAGE = {
	"text": "Reference text.",
	"source": "guidelines and content\\article-1.nxml",
	"page": 1,
	"jurisdiction": "US",
	"score": 0.9,
}


LIBRARY = LibraryCandidate("Kounis Syndrome", "kounis syndrome", "nxml/article-2.nxml", 0.7)


def _record(**overrides):
	data = {
		"query_type": "personal_case",
		"register": "patient",
		"facts": {},
		"positives": ["chest pain"],
		"negatives": [],
		"red_flags": [],
		"missing_critical": ["onset"],
		"decision": "ask",
		"questions": ["When did it start?", "Does it spread?"],
		"urgent_advice": "",
		"summary": "Adult with chest pain.",
	}
	trailing = overrides.pop("trailing", 0)
	data.update(overrides)
	return parse_case_record(data, trailing)


def _context(history=None) -> ConversationContext:
	return ConversationContext(
		summary="",
		history=history or [],
		older_messages=[],
		summarized_through_message_id=0,
	)


def _forbid(name):
	def fail(*args, **kwargs):
		raise AssertionError(f"{name} should not be called")

	return fail


@pytest.fixture
def stubs(monkeypatch):
	calls = {"retrieve": [], "answer": [], "legacy": [], "suggest": [], "candidates": []}
	monkeypatch.setattr(pipeline, "summarize_conversation", _forbid("summarize"))

	def suggest_candidates(findings):
		calls["suggest"].append(findings)
		return [LIBRARY]

	def build_differential(record, candidates=()):
		calls["candidates"].append(list(candidates))
		return DifferentialResult(
			entries=[
				DifferentialEntry("Stable angina", "common", [], []),
				DifferentialEntry("Aortic dissection", "cant_miss", [], []),
				DifferentialEntry("Kounis syndrome", "rare", [], []),
			],
			library_candidates=list(candidates),
		)

	monkeypatch.setattr(pipeline, "suggest_candidates", suggest_candidates)
	monkeypatch.setattr(pipeline, "build_differential", build_differential)

	def retrieve_for_case(summary, names, cap):
		calls["retrieve"].append((summary, names, cap))
		return [PASSAGE]

	def generate_case_answer(question, record, differential, passages, **kwargs):
		calls["answer"].append((record, differential))
		return "### Immediate actions & red flags\nPlan text."

	def retrieve_guidelines(query, limit):
		calls["legacy"].append(query)
		return [PASSAGE]

	monkeypatch.setattr(pipeline, "retrieve_for_case", retrieve_for_case)
	monkeypatch.setattr(pipeline, "generate_case_answer", generate_case_answer)
	monkeypatch.setattr(pipeline, "retrieve_guidelines", retrieve_guidelines)
	monkeypatch.setattr(
		pipeline, "generate_grounded_answer", lambda *a, **k: "Legacy answer."
	)
	return calls


def _turn(question="I have chest pain", history=None):
	return pipeline.answer_turn(question, _context(history), include_sources=False, limit=5)


def test_ask_returns_questions_without_retrieval(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record())
	monkeypatch.setattr(pipeline, "build_differential", _forbid("differential"))

	result = _turn()

	assert result.mode == "ask"
	assert result.passages == []
	assert is_question_turn(result.answer)
	assert "When did it start?" in result.answer
	assert stubs["retrieve"] == [] and stubs["answer"] == [] and stubs["legacy"] == []


def test_urgent_reply_starts_with_urgent_line(monkeypatch, stubs) -> None:
	record = _record(red_flags=["chest pain with sweating"], urgent_advice="Call 911 now.")
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: record)

	result = _turn()

	assert result.mode == "urgent"
	assert result.answer.splitlines()[0] == "Urgent: Call 911 now."
	assert result.answer.splitlines()[2] == "When did it start?"
	assert not is_question_turn(result.answer)
	assert result.passages == [PASSAGE]


def test_third_consecutive_turn_is_an_answer(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(trailing=2))
	history = [
		{"role": "user", "content": "I have chest pain"},
		{"role": "assistant", "content": "When did it start?"},
		{"role": "user", "content": "Yesterday"},
		{"role": "assistant", "content": "Does it spread?"},
	]

	result = _turn("No", history)

	assert result.mode == "answer"
	assert not is_question_turn(result.answer)
	record, _ = stubs["answer"][0]
	assert record.forced_answer is True


def test_answer_uses_differential_names_for_retrieval(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(decision="answer"))

	result = _turn()

	summary, names, cap = stubs["retrieve"][0]
	assert summary == "Adult with chest pain."
	assert names == ["Stable angina", "Aortic dissection", "Kounis syndrome"]
	assert cap == pipeline.settings.CASE_PASSAGE_LIMIT
	assert len(result.differential) == 3


def test_general_question_skips_differential(monkeypatch, stubs) -> None:
	monkeypatch.setattr(
		pipeline, "assess_turn", lambda *a: _record(query_type="general", decision="answer")
	)
	monkeypatch.setattr(pipeline, "build_differential", _forbid("differential"))

	_turn("What is angina?")

	assert stubs["retrieve"][0][1] == []


def test_intake_failure_falls_back(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: None)

	result = _turn()

	assert result.mode == "fallback"
	assert result.answer == "Legacy answer."
	assert stubs["legacy"]


def test_answer_failure_falls_back_keeping_urgent_line(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(red_flags=["x"]))

	def broken(*args, **kwargs):
		raise RuntimeError("bad output")

	monkeypatch.setattr(pipeline, "generate_case_answer", broken)

	result = _turn()

	assert result.mode == "fallback"
	assert result.answer.startswith("Urgent: ")
	assert result.answer.endswith("Legacy answer.")


def test_no_passages_returns_fixed_message(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(decision="answer"))
	monkeypatch.setattr(pipeline, "retrieve_for_case", lambda *a: [])

	result = _turn()

	assert result.mode == "no_passages"
	assert result.answer == pipeline.NO_PASSAGES_ANSWER


def test_unavailable_propagates(monkeypatch, stubs) -> None:
	def unavailable(*args):
		raise OllamaUnavailableError("down")

	monkeypatch.setattr(pipeline, "assess_turn", unavailable)

	with pytest.raises(OllamaUnavailableError):
		_turn()


def test_legacy_turn_is_single_step(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", _forbid("intake"))

	result = pipeline.legacy_turn("Chest pain", _context(), include_sources=False, limit=5)

	assert result.mode == "answer"
	assert result.answer == "Legacy answer."


def test_urgent_reply_drops_plan_lines_that_defer_care(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(red_flags=["chest pain"]))
	plan = "### Monitoring & follow-up\n- Check oxygen.\n- Follow up within 24–48 hours."
	monkeypatch.setattr(pipeline, "generate_case_answer", lambda *a, **k: plan)

	urgent = _turn()

	assert "Check oxygen." in urgent.answer
	assert "24–48 hours" not in urgent.answer


def test_non_urgent_reply_keeps_follow_up_timing(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(decision="answer"))
	plan = "### Monitoring & follow-up\n- Follow up within 24–48 hours."
	monkeypatch.setattr(pipeline, "generate_case_answer", lambda *a, **k: plan)

	assert "24–48 hours" in _turn().answer


# ---------------------------------------------------------------- 004 library candidates


def test_library_candidates_reach_the_differential(monkeypatch, stubs) -> None:
	record = _record(decision="answer", clinical_findings=["chest pain", "urticaria"])
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: record)
	monkeypatch.setattr(pipeline.settings, "LIBRARY_CANDIDATES", True)

	result = _turn()

	assert stubs["suggest"] == [["chest pain", "urticaria"]]
	assert stubs["candidates"] == [[LIBRARY]]
	assert result.library_candidates == [LIBRARY]
	assert stubs["retrieve"][0][1] == ["Stable angina", "Aortic dissection", "Kounis syndrome"]


def test_ask_turn_runs_no_candidate_search(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record())
	monkeypatch.setattr(pipeline, "suggest_candidates", _forbid("suggest"))

	result = _turn()

	assert result.mode == "ask" and result.library_candidates == []


def test_general_question_runs_no_candidate_search(monkeypatch, stubs) -> None:
	monkeypatch.setattr(
		pipeline, "assess_turn", lambda *a: _record(query_type="general", decision="answer")
	)
	monkeypatch.setattr(pipeline, "suggest_candidates", _forbid("suggest"))

	_turn("What is angina?")


def test_no_candidates_still_answers(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(decision="answer"))
	monkeypatch.setattr(pipeline, "suggest_candidates", lambda findings: [])

	result = _turn()

	assert result.mode == "answer"
	assert stubs["candidates"] == [[]]
	assert result.library_candidates == []


def test_library_search_is_off_by_default(monkeypatch, stubs) -> None:
	monkeypatch.setattr(pipeline, "assess_turn", lambda *a: _record(decision="answer"))
	monkeypatch.setattr(pipeline.settings, "LIBRARY_CANDIDATES", False)
	monkeypatch.setattr(pipeline, "suggest_candidates", _forbid("suggest"))

	result = _turn()

	assert result.mode == "answer"
	assert stubs["candidates"] == [[]]
