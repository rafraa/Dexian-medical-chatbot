import json
from io import BytesIO

import pytest

import src.rag.generator as generator
import src.llm.ollama as ollama


def test_generate_grounded_answer_sends_labeled_sources(monkeypatch) -> None:
	requests = []
	response = BytesIO(
		json.dumps({"message": {"content": "A source-grounded answer [S1]."}}).encode()
	)
	monkeypatch.setattr(
		ollama,
		"urlopen",
		lambda request, timeout: requests.append((request, timeout)) or response,
	)
	passages = [
		{
			"text": "Relevant guideline text.",
			"source": "guideline.pdf",
			"page": 2,
			"jurisdiction": "US",
			"score": 0.95,
		}
	]

	answer = generator.generate_grounded_answer(
		"Question?",
		passages,
		include_sources=True,
	)

	request, timeout = requests[0]
	body = json.loads(request.data.decode())
	assert answer == "A source-grounded answer [S1]."
	assert request.full_url.endswith("/api/chat")
	assert timeout == 120
	assert body["stream"] is False
	assert body["keep_alive"] == ollama.OLLAMA_KEEP_ALIVE
	assert "guideline.pdf" in body["messages"][1]["content"]
	assert "[S1]" in body["messages"][1]["content"]


def test_generate_grounded_answer_rejects_empty_passages() -> None:
	with pytest.raises(ValueError, match="At least one passage"):
		generator.generate_grounded_answer("Question?", [])


def test_generate_grounded_answer_uses_thread_context_without_exposing_citations(
	monkeypatch,
) -> None:
	requests = []
	response = BytesIO(json.dumps({"message": {"content": "A concise answer."}}).encode())
	monkeypatch.setattr(
		ollama,
		"urlopen",
		lambda request, timeout: requests.append(request) or response,
	)
	passages = [
		{
			"text": "Relevant guideline text.",
			"source": "guideline.pdf",
			"page": 2,
			"jurisdiction": "EG",
			"score": 0.91,
		}
	]

	generator.generate_grounded_answer(
		"Has it worsened?",
		passages,
		history=[{"role": "user", "content": "My shoulder has hurt since yesterday."}],
		conversation_summary="Pain is in the left shoulder.",
	)

	body = json.loads(requests[0].data.decode())
	encoded_messages = json.dumps(body["messages"])
	assert "My shoulder has hurt since yesterday." in encoded_messages
	assert "Pain is in the left shoulder." in encoded_messages
	assert "Do not use source labels or citations unless the user explicitly asks" in body[
		"messages"
	][0]["content"]
	assert "usually 1-3 short sentences" in body["messages"][0]["content"]
	assert "Do not begin with phrases like" in body["messages"][0]["content"]
	assert "leading working diagnosis or ranked" in body["messages"][0]["content"]
	assert "than forcing everything into 1-3 sentences" in body["messages"][0]["content"]
	assert "guideline.pdf" not in encoded_messages


def test_summarize_conversation_compacts_older_context(monkeypatch) -> None:
	requests = []
	response = BytesIO(
		json.dumps({"message": {"content": "User reports pain since yesterday."}}).encode()
	)
	monkeypatch.setattr(
		ollama,
		"urlopen",
		lambda request, timeout: requests.append(request) or response,
	)

	summary = generator.summarize_conversation(
		"",
		[{"role": "user", "content": "My left shoulder started hurting yesterday."}],
	)

	body = json.loads(requests[0].data.decode())
	assert summary == "User reports pain since yesterday."
	assert "My left shoulder started hurting yesterday." in body["messages"][1]["content"]


def _passage() -> dict:
	return {
		"text": "Relevant guideline text.",
		"source": "guideline.pdf",
		"page": 2,
		"jurisdiction": "US",
		"score": 0.9,
	}


def _reply(monkeypatch, content: str, requests: list) -> None:
	monkeypatch.setattr(
		ollama,
		"urlopen",
		lambda request, timeout: requests.append(request)
		or BytesIO(json.dumps({"message": {"content": content}}).encode()),
	)


def test_citation_instructions_do_not_contradict_when_sources_enabled(monkeypatch) -> None:
	requests = []
	_reply(monkeypatch, "Answer [S1].", requests)

	generator.generate_grounded_answer("Question?", [_passage()], include_sources=True)

	system_prompt = json.loads(requests[0].data.decode())["messages"][0]["content"]
	assert generator.CITATIONS_ON_RULE in system_prompt
	assert "Do not use source labels" not in system_prompt
	assert "provide citations only if the user asks" not in system_prompt


def test_thinking_blocks_are_removed_from_answers(monkeypatch) -> None:
	_reply(monkeypatch, "<think>\nreasoning about doses\n</think>\n\nTake it daily.", [])

	answer = generator.generate_grounded_answer("Question?", [_passage()])

	assert answer == "Take it daily."


def test_answer_that_is_only_a_thinking_block_is_rejected(monkeypatch) -> None:
	_reply(monkeypatch, "<think>nothing else</think>", [])

	with pytest.raises(RuntimeError, match="empty or invalid"):
		generator.generate_grounded_answer("Question?", [_passage()])


def _case_record(**overrides):
	from src.clinical.intake import parse_case_record

	data = {
		"query_type": "personal_case",
		"register": "patient",
		"facts": {"age": "40"},
		"positives": ["cough"],
		"negatives": [],
		"red_flags": [],
		"missing_critical": [],
		"decision": "answer",
		"questions": [],
		"summary": "40-year-old with cough.",
	}
	trailing = overrides.pop("trailing", 0)
	data.update(overrides)
	return parse_case_record(data, trailing)


_CASE_PASSAGES = [
	{"text": "Excerpt.", "source": "a.nxml", "page": 1, "jurisdiction": "US", "score": 0.9}
]


def _capture_case_answer(monkeypatch, record, differential=None):
	calls = []
	monkeypatch.setattr(
		ollama, "chat", lambda messages, **kwargs: calls.append((messages, kwargs)) or "Answer"
	)
	generator.generate_case_answer("What now?", record, differential or [], _CASE_PASSAGES)
	messages, kwargs = calls[0]
	return messages[0]["content"], messages[-1]["content"], kwargs


def test_case_answer_selects_register(monkeypatch) -> None:
	patient, _, _ = _capture_case_answer(monkeypatch, _case_record())
	clinician, _, _ = _capture_case_answer(monkeypatch, _case_record(register="clinician"))

	assert generator.PATIENT_REGISTER in patient
	assert generator.CLINICIAN_REGISTER not in patient
	assert generator.CLINICIAN_REGISTER in clinician


def test_case_answer_lists_plan_sections_in_order(monkeypatch) -> None:
	from src.clinical.intake import NOT_COVERED_TEXT, PLAN_SECTIONS

	system, _, _ = _capture_case_answer(monkeypatch, _case_record())

	positions = [system.index(f"### {section}") for section in PLAN_SECTIONS]
	assert positions == sorted(positions)
	assert NOT_COVERED_TEXT in system


def test_case_answer_skips_plan_for_non_management_questions(monkeypatch) -> None:
	system, _, _ = _capture_case_answer(
		monkeypatch, _case_record(query_type="general", management_request=False)
	)

	assert "### First-line treatment" not in system
	assert generator.NO_PLAN_RULE in system


def test_case_answer_passes_differential_as_possibilities(monkeypatch) -> None:
	from src.clinical.differential import DifferentialEntry

	system, user, _ = _capture_case_answer(
		monkeypatch,
		_case_record(),
		[DifferentialEntry("Pertussis", "rare", ["cough"], ["no fever"])],
	)

	assert "possibilities" in system
	assert "1. Pertussis (less common)" in user
	assert "[rare]" not in user
	assert "Excerpt." in user


def test_case_answer_urgent_and_forced_rules(monkeypatch) -> None:
	plain, _, _ = _capture_case_answer(monkeypatch, _case_record())
	urgent, _, _ = _capture_case_answer(monkeypatch, _case_record(red_flags=["x"], decision="urgent"))
	forced, _, _ = _capture_case_answer(
		monkeypatch, _case_record(decision="ask", questions=["Q?"], trailing=2)
	)

	assert generator.URGENT_RULE not in plain and generator.FORCED_ANSWER_RULE not in plain
	assert generator.URGENT_RULE in urgent
	assert generator.FORCED_ANSWER_RULE in forced


def test_case_answer_uses_answer_model(monkeypatch) -> None:
	monkeypatch.setattr(generator.settings, "ANSWER_MODEL", "answer-model")

	_, _, kwargs = _capture_case_answer(monkeypatch, _case_record())

	assert kwargs["model"] == "answer-model"


def test_case_answer_rejects_empty_passages() -> None:
	with pytest.raises(ValueError, match="At least one passage"):
		generator.generate_case_answer("Q", _case_record(), [], [])


def test_case_answer_starts_with_diagnosis_and_skips_thinking(monkeypatch) -> None:
	from src.clinical.intake import PLAN_SECTIONS

	for register in ("patient", "clinician"):
		system, _, kwargs = _capture_case_answer(monkeypatch, _case_record(register=register))
		assert system.index(f"### {generator.DIAGNOSIS_HEADING}") < system.index(
			f"### {PLAN_SECTIONS[0]}"
		)
		assert kwargs["think"] is False


def test_case_answer_grounds_diagnosis_and_triages_red_flag_findings(monkeypatch) -> None:
	system, _, _ = _capture_case_answer(monkeypatch, _case_record())

	assert generator.DIAGNOSIS_GROUNDING_RULE in system
	assert "never within days" in system
	assert "new vision loss" in system


def test_intake_prompt_lists_bleeding_vision_and_syncope_red_flags() -> None:
	from src.clinical.intake import INTAKE_PROMPT

	for flag in ("new loss of vision", "black/bloody stools", "dizziness on standing", "new seizure"):
		assert flag in INTAKE_PROMPT
