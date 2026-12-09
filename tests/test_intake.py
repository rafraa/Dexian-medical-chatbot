import json

import pytest

import src.clinical.intake as intake
import src.llm.ollama as ollama
from src.clinical.intake import (
	CaseRecord,
	compose_questions,
	count_trailing_question_turns,
	is_question_turn,
	parse_case_record,
	urgent_line,
)


def _data(**overrides) -> dict:
	data = {
		"query_type": "personal_case",
		"register": "patient",
		"facts": {"age": "54", "sex": "male", "unknown_key": "x", "onset": ""},
		"positives": ["chest pain"],
		"negatives": ["fever"],
		"red_flags": [],
		"missing_critical": ["character of pain"],
		"decision": "ask",
		"questions": ["When did it start", "Does it spread anywhere?"],
		"urgent_advice": "",
		"summary": "54-year-old man with chest pain.",
	}
	data.update(overrides)
	return data


# ---------------------------------------------------------------- question-turn detector


def test_text_ending_with_question_mark_is_a_question_turn() -> None:
	assert is_question_turn("How long have you had it?  ")
	assert not is_question_turn("Rest and fluids should help.")


def test_text_with_a_plan_heading_is_not_a_question_turn() -> None:
	reply = "### First-line treatment\nIbuprofen.\n\nAny questions?"
	assert not is_question_turn(reply)


def test_trailing_count_stops_at_the_last_answer_turn() -> None:
	history = [
		{"role": "user", "content": "a"},
		{"role": "assistant", "content": "Here is the plan."},
		{"role": "user", "content": "b"},
		{"role": "assistant", "content": "How old are you?"},
		{"role": "user", "content": "c"},
		{"role": "assistant", "content": "Any fever?"},
	]
	assert count_trailing_question_turns(history) == 2
	assert count_trailing_question_turns(history[:2]) == 0
	assert count_trailing_question_turns([]) == 0


# ---------------------------------------------------------------- parsing and rules


def test_valid_json_becomes_a_case_record() -> None:
	record = parse_case_record(_data(), trailing_questions=0)

	assert isinstance(record, CaseRecord)
	assert record.decision == "ask"
	assert record.facts == {"age": "54", "sex": "male"}
	assert record.questions == ["When did it start?", "Does it spread anywhere?"]
	assert record.management_request is True


@pytest.mark.parametrize(
	"overrides",
	[
		{"query_type": "other"},
		{"register": "doctor"},
		{"decision": "maybe"},
		{"summary": None},
		{"positives": 42},
		{"facts": ["age"]},
	],
)
def test_values_outside_allowed_sets_are_unusable(overrides) -> None:
	assert parse_case_record(_data(**overrides), trailing_questions=0) is None


def test_non_object_is_unusable() -> None:
	assert parse_case_record(["ask"], trailing_questions=0) is None


def test_rule_general_questions_are_answered() -> None:
	record = parse_case_record(_data(query_type="general"), trailing_questions=0)
	assert record.decision == "answer"
	assert record.questions == []
	assert record.management_request is False


def test_rule_cap_forces_an_answer_after_two_question_turns() -> None:
	record = parse_case_record(_data(), trailing_questions=2)
	assert record.decision == "answer"
	assert record.forced_answer is True
	assert record.questions == []


def test_rule_ask_without_questions_becomes_answer() -> None:
	record = parse_case_record(_data(questions=[]), trailing_questions=0)
	assert record.decision == "answer"
	assert record.forced_answer is False


def test_rule_at_most_three_questions() -> None:
	record = parse_case_record(
		_data(questions=["A?", "B?", "C?", "D?"]), trailing_questions=0
	)
	assert record.questions == ["A?", "B?", "C?"]


def test_rule_red_flags_make_the_turn_urgent_with_one_question() -> None:
	record = parse_case_record(
		_data(red_flags=["chest pain with sweating"], questions=["A?", "B?"]),
		trailing_questions=0,
	)
	assert record.decision == "urgent"
	assert record.questions == ["A?"]


def test_red_flags_stay_urgent_even_at_the_cap() -> None:
	record = parse_case_record(
		_data(red_flags=["sudden severe headache"]), trailing_questions=2
	)
	assert record.decision == "urgent"


def test_explicit_management_flag_is_kept() -> None:
	record = parse_case_record(
		_data(query_type="general", management_request=True), trailing_questions=0
	)
	assert record.management_request is True


# ---------------------------------------------------------------- assess_turn


def test_assess_turn_uses_intake_model_in_json_mode(monkeypatch) -> None:
	calls = []

	def fake_chat(messages, **kwargs):
		calls.append((messages, kwargs))
		return json.dumps(_data())

	monkeypatch.setattr(ollama, "chat", fake_chat)
	monkeypatch.setattr(intake.settings, "INTAKE_MODEL", "intake-model")
	history = [
		{"role": "user", "content": "I have chest pain"},
		{"role": "assistant", "content": "How old are you?"},
	]

	record = intake.assess_turn("54", "", history)

	messages, kwargs = calls[0]
	assert record.decision == "ask"
	assert kwargs["model"] == "intake-model"
	assert kwargs["think"] is False
	assert kwargs["response_format"] == intake.INTAKE_SCHEMA
	assert "Latest user message:\n54" in messages[1]["content"]


def test_assess_turn_returns_none_on_invalid_json(monkeypatch) -> None:
	monkeypatch.setattr(ollama, "chat", lambda *a, **k: "not json")
	assert intake.assess_turn("hi", "", []) is None


def test_assess_turn_propagates_unavailable(monkeypatch) -> None:
	def unavailable(*args, **kwargs):
		raise ollama.OllamaUnavailableError("down")

	monkeypatch.setattr(ollama, "chat", unavailable)
	with pytest.raises(ollama.OllamaUnavailableError):
		intake.assess_turn("hi", "", [])


# ---------------------------------------------------------------- reply helpers


def test_compose_questions_single_and_grouped() -> None:
	one = parse_case_record(_data(questions=["How old are you?"]), trailing_questions=0)
	many = parse_case_record(_data(), trailing_questions=0)

	assert compose_questions(one) == "How old are you?"
	grouped = compose_questions(many)
	assert grouped.startswith("A few questions")
	assert "1. When did it start?" in grouped
	assert is_question_turn(grouped)


def test_urgent_line_always_starts_with_prefix() -> None:
	with_advice = parse_case_record(
		_data(red_flags=["x"], urgent_advice="Call 911 now."), trailing_questions=0
	)
	prefixed = parse_case_record(
		_data(red_flags=["x"], urgent_advice="Urgent: call 911."), trailing_questions=0
	)
	default = parse_case_record(_data(red_flags=["x"]), trailing_questions=0)

	assert urgent_line(with_advice) == "Urgent: Call 911 now."
	assert urgent_line(prefixed) == "Urgent: call 911."
	assert urgent_line(default).startswith("Urgent: ")


def test_finding_objects_and_strings_are_accepted() -> None:
	record = parse_case_record(
		_data(
			positives={"retrosternal pressure": "yes", "exertional": ""},
			negatives="no syncope",
		),
		trailing_questions=0,
	)
	assert record.positives == ["retrosternal pressure: yes", "exertional"]
	assert record.negatives == ["no syncope"]


# ---------------------------------------------------------------- FR-034 repeated questions


def test_repeated_question_is_dropped_and_others_kept() -> None:
	earlier = ["Have you noticed any other symptoms such as cough, runny nose, or fatigue?"]
	record = intake.parse_case_record(
		_data(
			questions=[
				"Have you been experiencing any other symptoms such as cough, runny nose, or fatigue?",
				"Does it hurt to turn your head?",
			]
		),
		0,
		asked_before=earlier,
	)
	assert record.questions == ["Does it hurt to turn your head?"]
	assert record.decision == "ask"


def test_ask_turn_with_only_repeated_questions_becomes_an_answer() -> None:
	record = intake.parse_case_record(
		_data(questions=["Do you have a fever?"]), 0, asked_before=["Any fever?"]
	)
	assert record.decision == "answer"
	assert record.questions == []


def test_urgent_follow_up_question_is_not_repeated() -> None:
	record = intake.parse_case_record(
		_data(decision="urgent", red_flags=["chest pain"], questions=["Any fever?"]),
		0,
		asked_before=["Do you have a fever?"],
	)
	assert record.decision == "urgent"
	assert record.questions == []


def test_earlier_questions_are_read_from_assistant_turns() -> None:
	history = [
		{"role": "user", "content": "Sore throat. Is it serious?"},
		{"role": "assistant", "content": "A few questions so I can help properly:\n1. Any fever?\n2. How old are you?"},
		{"role": "assistant", "content": "### Likely diagnosis\nTonsillitis.\nWould you like more detail?"},
	]
	assert intake.earlier_questions(history) == [
		"Any fever?",
		"How old are you?",
		"Would you like more detail?",
	]


@pytest.mark.parametrize(
	"raw",
	["Any trauma", "Any trauma?", "Any trauma ?", "Any trauma?\u200b", "Any trauma?.", "Any trauma??", "Any trauma? "],
)
def test_question_ends_with_exactly_one_question_mark(raw) -> None:
	assert intake._question(raw) == "Any trauma?"


# ---------------------------------------------------------------- clinical findings (004 FR-001)


def test_clinical_findings_are_cleaned_and_capped() -> None:
	findings = ["  proximal muscle weakness ", "", "hyponatremia (Na 128)"] + [f"finding {i}" for i in range(12)]
	record = parse_case_record(_data(clinical_findings=findings), 0)
	assert record.clinical_findings[:2] == ["proximal muscle weakness", "hyponatremia (Na 128)"]
	assert len(record.clinical_findings) == intake.MAX_CLINICAL_FINDINGS


@pytest.mark.parametrize("value", [None, [], ["  "], 5])
def test_clinical_findings_fall_back_to_positives(value) -> None:
	data = _data(positives=["weak arms", "dark urine"])
	if value is None:
		data.pop("clinical_findings", None)
	else:
		data["clinical_findings"] = value
	record = parse_case_record(data, 0)
	assert record is not None
	assert record.clinical_findings == ["weak arms", "dark urine"]


def test_intake_schema_and_prompt_ask_for_clinical_terms() -> None:
	assert "clinical_findings" in intake.INTAKE_SCHEMA["required"]
	assert "proximal muscle" in intake.INTAKE_PROMPT
	assert "hyponatremia" in intake.INTAKE_PROMPT
	assert "Keep the user's own words" in intake.INTAKE_PROMPT
