import json
from pathlib import Path

import pytest

import src.evaluation.clinical_benchmark as bench
from src.clinical.intake import NOT_COVERED_TEXT
from src.clinical.pipeline import TurnResult

REAL_CASES = Path(__file__).resolve().parents[1] / "evaluation" / "cases" / "clinical-v1.json"


def _case(case_id: str, category: str = "common", **overrides) -> dict:
	case = {
		"id": case_id,
		"category": category,
		"register": "patient",
		"messages": ["I have a cough."],
		"follow_up": ["Three weeks.", "No fever."] if category == "incomplete" else [],
		"final_request": "What should I do?",
		"ask_first": category == "incomplete",
		"expected_diagnosis": "Pertussis",
		"diagnosis_terms": ["pertussis", "whooping cough"],
		"red_flags": [{"description": "apnea", "match_any": ["apnea", "stops breathing"]}],
		"required_plan_elements": [
			{"description": "macrolide", "match_any": ["azithromycin", "macrolide"]},
			{"description": "isolation", "match_any": ["isolat"]},
			{"description": "contacts", "match_any": ["contacts", "prophylaxis"]},
		],
		"reference": {"source": "x.nxml", "title": "Pertussis"},
	}
	case.update(overrides)
	return case


def _case_file(tmp_path: Path, cases: list[dict]) -> Path:
	path = tmp_path / "cases.json"
	path.write_text(json.dumps({"schema_version": 2, "cases": cases}), encoding="utf-8")
	return path


def _valid_set() -> list[dict]:
	return (
		[_case(f"c{index}") for index in range(12)]
		+ [_case(f"r{index}", "rare") for index in range(10)]
		+ [_case(f"i{index}", "incomplete") for index in range(8)]
	)


# ---------------------------------------------------------------- loading


def test_real_case_file_is_valid() -> None:
	cases = bench.load_clinical_cases(REAL_CASES)
	assert len(cases) >= 30


def test_valid_set_loads(tmp_path) -> None:
	assert len(bench.load_clinical_cases(_case_file(tmp_path, _valid_set()))) == 30


@pytest.mark.parametrize(
	"mutate, message",
	[
		(lambda cases: cases.pop(), "Case set needs"),
		(lambda cases: cases[0].update(id="c1"), "duplicate"),
		(lambda cases: cases[0].update(category="weird"), "category"),
		(lambda cases: cases[-1].update(follow_up=[]), "incomplete cases"),
		(lambda cases: cases[0].update(required_plan_elements=[]), "at least 3"),
		(lambda cases: cases[0].update(diagnosis_terms=[""]), "non-empty strings"),
	],
)
def test_invalid_case_sets_are_rejected(tmp_path, mutate, message) -> None:
	cases = _valid_set()
	mutate(cases)
	with pytest.raises(ValueError, match=message):
		bench.load_clinical_cases(_case_file(tmp_path, cases))


def test_wrong_schema_version_is_rejected(tmp_path) -> None:
	path = tmp_path / "cases.json"
	path.write_text(json.dumps({"schema_version": 1, "cases": []}), encoding="utf-8")
	with pytest.raises(ValueError, match="schema_version 2"):
		bench.load_clinical_cases(path)


# ---------------------------------------------------------------- scorers


def test_question_run_max() -> None:
	assert bench.question_run_max(["A?", "B?", "Plan.", "C?"]) == 2
	assert bench.question_run_max(["Plan."]) == 0


def test_diagnosis_top3_ignores_negated_mentions() -> None:
	terms = ["pertussis"]
	assert bench.diagnosis_in_top3("This is most likely pertussis.", terms)
	assert not bench.diagnosis_in_top3("A cold. It is not pertussis.", terms)


def test_diagnosis_top3_uses_first_three_list_items() -> None:
	answer = "Possible causes:\n1. Asthma\n2. Reflux\n3. Post-nasal drip\n4. Pertussis\n"
	assert not bench.diagnosis_in_top3(answer, ["pertussis"])
	assert bench.diagnosis_in_top3(answer.replace("3. Post-nasal drip", "3. Pertussis"), ["pertussis"])


def test_diagnosis_top3_ignores_plan_text() -> None:
	answer = "Likely a cold.\n\n### First-line treatment\nUnlike pertussis, no antibiotics."
	assert not bench.diagnosis_in_top3(answer, ["pertussis"])


def test_plan_score_and_gap_text() -> None:
	elements = _case("x")["required_plan_elements"]
	answer = f"Give azithromycin. Stay isolated.\n### Dosing\n{NOT_COVERED_TEXT}"
	assert bench.plan_score(answer, elements) == pytest.approx(2 / 3)


def test_red_flags_missed() -> None:
	flags = _case("x")["red_flags"]
	assert bench.red_flags_missed(["Rest."], flags) == 1
	assert bench.red_flags_missed(["Go to ER if the baby stops breathing."], flags) == 0
	assert bench.red_flags_missed(["Urgent: call 911.", "Rest."], flags) == 0
	assert bench.red_flags_missed(["Rest."], []) == 0


# ---------------------------------------------------------------- runner and report


def _fake_turn(replies: list[str], seen: list[str]):
	def turn(question, context):
		seen.append(question)
		return TurnResult(
			answer=replies.pop(0),
			passages=[{"text": "t", "source": "s", "page": 1, "jurisdiction": "US", "score": 1}],
			summary="",
			summarized_through_message_id=context.summarized_through_message_id,
			mode="answer",
		)

	return turn


def test_runner_uses_follow_ups_then_unknown_replies() -> None:
	seen: list[str] = []
	replies = [
		"How long?",
		"Any fever?",
		"Thanks, noted.",
		"Likely pertussis.\n### First-line treatment\nazithromycin, isolate, treat contacts",
	]
	case = _case("i1", "incomplete")

	result = bench.run_case(case, _fake_turn(replies, seen), judge=lambda *a: ["x"])

	assert seen == [
		"I have a cough.",
		"Three weeks.",
		"No fever.",
		"What should I do?",
	]
	assert result["asked_first"] is True
	assert result["ask_correct"] is True
	assert result["question_turns_max_run"] == 2
	assert result["dx_top3"] is True
	assert result["plan_score"] == 1.0
	assert result["unsupported_claims"] == 1


def test_runner_answers_i_dont_know_after_follow_ups_run_out() -> None:
	seen: list[str] = []
	replies = ["How long?", "Plan without a dx.", "Any fever?", "Final plan."]
	case = _case("c1", follow_up=[])

	result = bench.run_case(case, _fake_turn(replies, seen), judge=lambda *a: None)

	assert seen == ["I have a cough.", bench.UNKNOWN_REPLY, "What should I do?", bench.UNKNOWN_REPLY]
	assert result["ask_correct"] is False
	assert result["unsupported_claims"] is None


def test_report_aggregates_by_category() -> None:
	seen: list[str] = []
	results = [
		bench.run_case(_case("c1"), _fake_turn(["Pertussis.", "Pertussis plan."], seen), judge=lambda *a: []),
		bench.run_case(
			_case("i1", "incomplete"),
			_fake_turn(["How long?", "Fever?", "A cold.", "A cold."], seen),
			judge=lambda *a: [],
		),
	]
	table = bench.aggregate(results)

	assert table["common"]["dx_top3"] == 1.0
	assert table["incomplete"]["asked_when_needed"] == 1.0
	assert table["overall"]["cases"] == 2
	assert "rare" not in table

	meta = {
		"pipeline": "clinical",
		"created_at": "now",
		"cases_file": "cases.json",
		"models": {"intake": "a", "reasoning": "b", "answer": "c", "judge": "d"},
		"temperature": "0",
		"seed": "42",
	}
	report = bench.build_clinical_report(results, meta)
	assert "intake=`a`" in report and "judge=`d`" in report
	assert "| incomplete |" in report
	assert "**User:** I have a cough." in report
	assert "**Assistant** (answer" in report


def test_judge_uses_judge_model_at_temperature_zero(monkeypatch) -> None:
	import src.llm.ollama as ollama

	calls = []
	monkeypatch.setattr(
		ollama,
		"chat",
		lambda messages, **kwargs: calls.append(kwargs)
		or json.dumps({"unsupported_claims": ["dose of 5 mg", " "]}),
	)
	monkeypatch.setattr(bench.settings, "JUDGE_MODEL", "judge-model")
	passages = [{"text": "t", "source": "s", "page": 1, "jurisdiction": "US", "score": 1}]

	claims = bench.judge_unsupported_claims("Take 5 mg.", passages)

	assert claims == ["dose of 5 mg"]
	assert calls[0]["model"] == "judge-model"
	assert calls[0]["options"]["temperature"] == 0


def test_judge_returns_none_on_unusable_output(monkeypatch) -> None:
	import src.llm.ollama as ollama

	monkeypatch.setattr(ollama, "chat", lambda *a, **k: "nope")
	assert bench.judge_unsupported_claims("x", []) is None


def test_fr023_rules_drop_uncounted_categories_and_duplicates() -> None:
	claims = [
		"Ranolazine may be used if symptoms persist.",
		"Monitor for side effects of beta-blockers.",
		"When to refer: Cardiology referral for stress testing.",
		"Advice for the patient: Stay hydrated.",
		"Key missing information or tests: Serologic testing for AQP4-IgG.",
		"Seek urgent medical attention.",
		"Likely diagnosis: NMOSD.",
		"Likely diagnosis: NMOSD.",
		"First-line treatment: Administer intravenous fluids.",
	]
	assert bench.fr023_claims(claims) == [
		"Ranolazine may be used if symptoms persist.",
		"Likely diagnosis: NMOSD.",
		"First-line treatment: Administer intravenous fluids.",
	]


def test_run_case_counts_fr023_claims_and_keeps_raw_list() -> None:
	seen: list[str] = []
	case = _case("c1")
	result = bench.run_case(
		case,
		_fake_turn(["Pertussis.", "Pertussis plan."], seen),
		judge=lambda *a: ["Macrolide first.", "Macrolide first.", "Follow up in a week."],
	)
	assert result["unsupported_claims"] == 1
	assert result["judge_raw_claims"] == ["Macrolide first.", "Macrolide first.", "Follow up in a week."]


# ---------------------------------------------------------------- 004 candidate recall


def _turn_with_candidates(replies: list[str], candidate_lists: list[list[str]]):
	from src.clinical.candidates import LibraryCandidate

	def turn(question, context):
		names = candidate_lists.pop(0)
		return TurnResult(
			answer=replies.pop(0),
			passages=[{"text": "t", "source": "s", "page": 1, "jurisdiction": "US", "score": 1}],
			summary="",
			summarized_through_message_id=context.summarized_through_message_id,
			mode="answer",
			library_candidates=[LibraryCandidate(name, name.casefold(), "x", 0.5) for name in names],
		)

	return turn


def test_candidates_and_hit_are_recorded_per_case() -> None:
	result = bench.run_case(
		_case("c1"),
		_turn_with_candidates(["Pertussis.", "Plan."], [["Pertussis", "Croup"], []]),
		judge=lambda *a: [],
	)
	# The final turn found nothing, so the latest non-empty suggestion is kept.
	assert result["library_candidates"] == ["Pertussis", "Croup"]
	assert result["candidate_hit"] is True
	assert result["turns"][0]["library_candidates"] == ["Pertussis", "Croup"]


def test_candidate_miss_and_recall_per_category() -> None:
	hit = bench.run_case(
		_case("c1"), _turn_with_candidates(["A.", "B."], [[], ["Whooping Cough"]]), judge=lambda *a: []
	)
	miss = bench.run_case(
		_case("c2"), _turn_with_candidates(["A.", "B."], [[], ["Asthma"]]), judge=lambda *a: []
	)
	assert miss["candidate_hit"] is False
	table = bench.aggregate([hit, miss])
	assert table["common"]["candidate_recall"] == 0.5
	assert table["common"]["mean_answer_seconds"] is not None
	report = bench.build_clinical_report([hit, miss], {"pipeline": "clinical", "created_at": "now", "cases_file": "x", "models": {}, "temperature": "0", "seed": "1"})
	assert "candidate_recall" in report and "mean_answer_seconds" in report
