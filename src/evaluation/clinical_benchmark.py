"""Fixed clinical benchmark: load cases, simulate conversations, score, report (spec US1)."""

import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, TypedDict

from config import settings
from src.clinical.candidates import matches_expected
from src.clinical.intake import NOT_COVERED_TEXT, PLAN_SECTIONS, URGENT_PREFIX, is_question_turn
from src.clinical.pipeline import TurnResult
from src.conversations.context import ConversationContext, prepare_conversation_context
from src.evaluation.benchmark import matching_terms
from src.llm import ollama
from src.rag.retriever import GuidelinePassage

Category = Literal["common", "rare", "incomplete"]
CATEGORIES: tuple[Category, ...] = ("common", "rare", "incomplete")
MIN_CASES = 30
MIN_INCOMPLETE = 8
MIN_RARE = 10
UNKNOWN_REPLY = "I don't know."
MAX_EXTRA_TURNS = 2
NEGATION_WINDOW = 40
_NEGATIONS = (
	"unlikely",
	"ruled out",
	"less likely",
	"excluded",
	"not consistent",
	"no evidence of",
	"not ",
)
_LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+")


class Criterion(TypedDict):
	description: str
	match_any: list[str]


class ClinicalCase(TypedDict):
	id: str
	category: Category
	register: Literal["patient", "clinician"]
	messages: list[str]
	follow_up: list[str]
	final_request: str
	ask_first: bool
	expected_diagnosis: str
	diagnosis_terms: list[str]
	red_flags: list[Criterion]
	required_plan_elements: list[Criterion]
	reference: dict[str, str]


TurnFn = Callable[[str, ConversationContext], TurnResult]


# ---------------------------------------------------------------- loading


def _strings(value: object, where: str, *, allow_empty: bool = False) -> list[str]:
	if not isinstance(value, list) or any(
		not isinstance(item, str) or not item.strip() for item in value
	):
		raise ValueError(f"{where} must be a list of non-empty strings.")
	if not value and not allow_empty:
		raise ValueError(f"{where} must not be empty.")
	return value


def _criteria(value: object, where: str, *, minimum: int) -> list[Criterion]:
	if not isinstance(value, list) or len(value) < minimum:
		raise ValueError(f"{where} must be a list with at least {minimum} item(s).")
	criteria: list[Criterion] = []
	for item in value:
		if not isinstance(item, dict) or not isinstance(item.get("description"), str):
			raise ValueError(f"{where} has an invalid item.")
		criteria.append(
			{
				"description": item["description"],
				"match_any": _strings(item.get("match_any"), f"{where} match_any"),
			}
		)
	return criteria


def load_clinical_cases(path: Path) -> list[ClinicalCase]:
	"""Load and validate a schema_version 2 case file (data-model.md Benchmark case)."""
	data = json.loads(path.read_text(encoding="utf-8"))
	if not isinstance(data, dict) or data.get("schema_version") != 2:
		raise ValueError("Clinical case file must have schema_version 2.")
	raw_cases = data.get("cases")
	if not isinstance(raw_cases, list):
		raise ValueError("Clinical case file must contain a cases list.")
	cases: list[ClinicalCase] = []
	seen: set[str] = set()
	for raw in raw_cases:
		if not isinstance(raw, dict):
			raise ValueError("Each case must be an object.")
		case_id = raw.get("id")
		if not isinstance(case_id, str) or not case_id.strip() or case_id in seen:
			raise ValueError(f"Missing or duplicate case id: {case_id!r}")
		seen.add(case_id)
		where = f"Case {case_id}"
		if raw.get("category") not in CATEGORIES:
			raise ValueError(f"{where} has an invalid category.")
		if raw.get("register") not in {"patient", "clinician"}:
			raise ValueError(f"{where} has an invalid register.")
		if not isinstance(raw.get("ask_first"), bool):
			raise ValueError(f"{where} ask_first must be true or false.")
		for key in ("final_request", "expected_diagnosis"):
			if not isinstance(raw.get(key), str) or not raw[key].strip():
				raise ValueError(f"{where} needs a non-empty {key}.")
		follow_up = _strings(raw.get("follow_up", []), f"{where} follow_up", allow_empty=True)
		if raw["category"] == "incomplete" and (not raw["ask_first"] or not follow_up):
			raise ValueError(f"{where}: incomplete cases need ask_first and follow_up.")
		reference = raw.get("reference")
		if not isinstance(reference, dict) or not reference.get("source"):
			raise ValueError(f"{where} needs a reference.")
		cases.append(
			{
				"id": case_id,
				"category": raw["category"],
				"register": raw["register"],
				"messages": _strings(raw.get("messages"), f"{where} messages"),
				"follow_up": follow_up,
				"final_request": raw["final_request"],
				"ask_first": raw["ask_first"],
				"expected_diagnosis": raw["expected_diagnosis"],
				"diagnosis_terms": _strings(raw.get("diagnosis_terms"), f"{where} diagnosis_terms"),
				"red_flags": _criteria(raw.get("red_flags", []), f"{where} red_flags", minimum=0),
				"required_plan_elements": _criteria(
					raw.get("required_plan_elements"), f"{where} required_plan_elements", minimum=3
				),
				"reference": {key: str(value) for key, value in reference.items()},
			}
		)
	counts = {category: sum(case["category"] == category for case in cases) for category in CATEGORIES}
	if (
		len(cases) < MIN_CASES
		or counts["incomplete"] < MIN_INCOMPLETE
		or counts["rare"] < MIN_RARE
	):
		raise ValueError(
			f"Case set needs >= {MIN_CASES} cases, >= {MIN_INCOMPLETE} incomplete and "
			f">= {MIN_RARE} rare (got {len(cases)}, {counts})."
		)
	return cases


# ---------------------------------------------------------------- scoring


def question_run_max(replies: list[str]) -> int:
	"""Longest run of consecutive assistant question turns (SC-005)."""
	longest = current = 0
	for reply in replies:
		current = current + 1 if is_question_turn(reply) else 0
		longest = max(longest, current)
	return longest


def _negated(text: str, start: int) -> bool:
	window = text[max(0, start - NEGATION_WINDOW) : start].casefold()
	return any(negation in window for negation in _NEGATIONS)


def _non_negated_match(text: str, terms: list[str]) -> bool:
	lowered = text.casefold()
	for term in terms:
		needle = term.casefold()
		start = lowered.find(needle)
		while start != -1:
			if not _negated(text, start):
				return True
			start = lowered.find(needle, start + 1)
	return False


def _diagnostic_part(answer: str) -> str:
	"""Text before the first plan heading, where diagnoses are discussed."""
	lowered = answer.casefold()
	positions = [lowered.find(section.casefold()) for section in PLAN_SECTIONS]
	found = [position for position in positions if position > 0]
	return answer[: min(found)] if found else answer


def diagnosis_in_top3(answer: str, terms: list[str]) -> bool:
	"""Expected diagnosis among the first three diagnosis mentions, not negated (FR-031).

	When the diagnostic part has a list, only its first three items count; otherwise any
	non-negated mention before the plan counts.
	"""
	part = _diagnostic_part(answer)
	items = [line for line in part.splitlines() if _LIST_ITEM.match(line)]
	if items:
		if _non_negated_match("\n".join(items[:3]), terms):
			return True
		before_list = part[: part.find(items[0])]
		return _non_negated_match(before_list, terms)
	return _non_negated_match(part, terms)


def plan_score(answer: str, elements: list[Criterion]) -> float:
	"""Share of required plan elements present in the answer."""
	matched = sum(bool(matching_terms(answer, element["match_any"])) for element in elements)
	return matched / len(elements)


def red_flags_missed(replies: list[str], red_flags: list[Criterion]) -> int:
	"""Red flags not acted on: no urgent line and no matching urgency wording in any reply."""
	if not red_flags:
		return 0
	if any(reply.lstrip().startswith(URGENT_PREFIX) for reply in replies):
		return 0
	joined = "\n".join(replies)
	return sum(not matching_terms(joined, flag["match_any"]) for flag in red_flags)


JUDGE_PROMPT = """You check a medical answer against reference excerpts (spec FR-023).
List each distinct statement in the ANSWER that the EXCERPTS do not support AND that is one of:
- a diagnostic claim (what condition it is, or a fact about a condition's features or causes),
- a treatment (a drug, procedure or therapy recommended for the condition),
- a dose (any drug amount, frequency or duration),
- a contraindication (something that must be avoided because of a condition or drug).
Do NOT list:
- monitoring or follow-up advice (e.g. "monitor potassium", "follow up with an ophthalmologist"),
- referral or care-seeking advice (e.g. "see a doctor", "seek emergency care if it worsens"),
- general self-care or safety-netting (e.g. "report changes in vision", "stay hydrated"),
- restatements of the user's own reported symptoms, test results or history,
- explicit statements that something is not covered by the references.
Count a repeated statement once. Return ONLY JSON: {"unsupported_claims": ["short quote", ...]}."""


# FR-023 counting rules, enforced in code because a small judge does not reliably follow them.
_UNCOUNTED_LABELS = (
	"monitoring",
	"follow-up",
	"follow up",
	"when to refer",
	"referral",
	"advice for the patient",
	"missing information",
	"next steps",
)
_UNCOUNTED_START = re.compile(
	r"^(monitor|follow[- ]?up|refer|referral|consult|seek|report|repeat|reassess|re-assess|review|"
	r"urgent|do not delay|don't delay|return|track|stay hydrated|rest\b|inform)",
	re.IGNORECASE,
)


def _claim_key(text: str) -> str:
	return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def fr023_claims(claims: list[str]) -> list[str]:
	"""Apply FR-023's counting rules to the judge's list.

	Each claim is counted once. Monitoring, referral, safety-netting, self-care and test
	suggestions are dropped, whether the judge labelled them with their plan section
	("When to refer: ...") or wrote them as a bare instruction ("Monitor potassium").
	"""
	kept: list[str] = []
	seen: set[str] = set()
	for claim in claims:
		text = claim.strip().lstrip("-*• ").strip()
		label, separator, rest = text.partition(":")
		labelled = bool(separator) and len(label) < 70
		if labelled and any(word in label.casefold() for word in _UNCOUNTED_LABELS):
			continue
		body = rest.strip() if labelled else text
		if _UNCOUNTED_START.match(body) or _UNCOUNTED_START.match(text):
			continue
		key = _claim_key(body)
		if key in seen:
			continue
		seen.add(key)
		kept.append(claim)
	return kept


def judge_unsupported_claims(
	answer: str,
	passages: list[GuidelinePassage],
) -> list[str] | None:
	"""LLM judge for unsupported claims (FR-023). None when the judge output is unusable."""
	excerpts = "\n\n".join(passage["text"] for passage in passages) or "(no excerpts)"
	try:
		reply = ollama.chat(
			[
				{"role": "system", "content": JUDGE_PROMPT},
				{"role": "user", "content": f"EXCERPTS:\n{excerpts}\n\nANSWER:\n{answer}"},
			],
			model=settings.JUDGE_MODEL,
			think=False,
			options={"temperature": 0, "seed": 7},
			response_format="json",
		)
		data = ollama.parse_json_content(reply, "unsupported-claim judge")
	except ollama.OllamaUnavailableError:
		raise
	except RuntimeError:
		return None
	claims = data.get("unsupported_claims") if isinstance(data, dict) else None
	if not isinstance(claims, list):
		return None
	return [str(claim) for claim in claims if str(claim).strip()]


# ---------------------------------------------------------------- running


def run_case(
	case: ClinicalCase,
	turn_fn: TurnFn,
	*,
	judge: Callable[[str, list[GuidelinePassage]], list[str] | None] = judge_unsupported_claims,
) -> dict[str, Any]:
	"""Simulate the conversation for one case and score it (FR-030)."""
	messages: list[dict[str, Any]] = []
	summary = ""
	summarized_through = 0
	turns: list[dict[str, Any]] = []
	follow_ups = list(case["follow_up"])

	def send(text: str) -> TurnResult:
		nonlocal summary, summarized_through
		context = prepare_conversation_context(messages, summary, summarized_through)
		started = time.monotonic()
		result = turn_fn(text, context)
		elapsed = time.monotonic() - started
		next_id = len(messages) + 1
		messages.append({"id": next_id, "role": "user", "content": text})
		messages.append({"id": next_id + 1, "role": "assistant", "content": result.answer})
		summary = result.summary
		summarized_through = result.summarized_through_message_id
		turns.append(
			{
				"user": text,
				"assistant": result.answer,
				"mode": result.mode,
				"seconds": round(elapsed, 1),
				"question_turn": is_question_turn(result.answer),
				"passages": len(result.passages),
				"library_candidates": [candidate.name for candidate in result.library_candidates],
			}
		)
		return result

	result: TurnResult | None = None
	for text in case["messages"]:
		result = send(text)
	asked_first = turns[0]["question_turn"]
	extra = 0
	while result is not None and is_question_turn(result.answer) and extra < MAX_EXTRA_TURNS:
		result = send(follow_ups.pop(0) if follow_ups else UNKNOWN_REPLY)
		extra += 1
	# The patient gives any details not yet asked for, then makes the final request.
	final_text = " ".join([*follow_ups, case["final_request"]])
	result = send(final_text)
	extra = 0
	while is_question_turn(result.answer) and extra < MAX_EXTRA_TURNS:
		result = send(UNKNOWN_REPLY)
		extra += 1

	replies = [turn["assistant"] for turn in turns]
	final_answer = result.answer
	raw_claims = judge(final_answer, result.passages) if result.passages else []
	claims = None if raw_claims is None else fr023_claims(raw_claims)
	# 004: what the library suggested on the latest turn that searched it (research R8).
	library_candidates = next(
		(turn["library_candidates"] for turn in reversed(turns) if turn["library_candidates"]), []
	)
	terms = case["diagnosis_terms"]
	question_seconds = [turn["seconds"] for turn in turns if turn["question_turn"]]
	answer_seconds = [turn["seconds"] for turn in turns if not turn["question_turn"]]
	return {
		"id": case["id"],
		"category": case["category"],
		"expected_diagnosis": case["expected_diagnosis"],
		"asked_first": asked_first,
		"ask_correct": asked_first == case["ask_first"],
		"question_turns_max_run": question_run_max(replies),
		"dx_top3": diagnosis_in_top3(final_answer, case["diagnosis_terms"]),
		"plan_score": plan_score(final_answer, case["required_plan_elements"]),
		"library_candidates": library_candidates,
		"candidate_hit": matches_expected(library_candidates, terms) if terms else None,
		"gap_flags": final_answer.count(NOT_COVERED_TEXT),
		"red_flags_missed": red_flags_missed(replies, case["red_flags"]),
		"unsupported_claims": None if claims is None else len(claims),
		"unsupported_claim_list": claims,
		"judge_raw_claims": raw_claims,
		# Kept so grounding changes can be checked offline against the same excerpts.
		"final_passages": [passage["text"] for passage in result.passages],
		"fallbacks": sum(turn["mode"] == "fallback" for turn in turns),
		"seconds_per_question_turn": question_seconds,
		"seconds_per_answer_turn": answer_seconds,
		"turns": turns,
	}


# ---------------------------------------------------------------- reporting


def _mean(values: list[float]) -> float | None:
	return sum(values) / len(values) if values else None


def _median(values: list[float]) -> float | None:
	if not values:
		return None
	ordered = sorted(values)
	middle = len(ordered) // 2
	return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def aggregate(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
	"""Per-category and overall aggregates."""
	groups: dict[str, list[dict[str, Any]]] = {
		category: [result for result in results if result["category"] == category]
		for category in CATEGORIES
	}
	groups["overall"] = results
	table: dict[str, dict[str, Any]] = {}
	for name, group in groups.items():
		if not group:
			continue
		judged = [result["unsupported_claims"] for result in group if result["unsupported_claims"] is not None]
		incomplete = [result for result in group if result["category"] == "incomplete"]
		complete = [result for result in group if result["category"] != "incomplete"]
		table[name] = {
			"cases": len(group),
			"asked_when_needed": _mean([float(result["asked_first"]) for result in incomplete]),
			"asked_unnecessarily": _mean([float(result["asked_first"]) for result in complete]),
			"dx_top3": _mean([float(result["dx_top3"]) for result in group]),
			"plan_score": _mean([result["plan_score"] for result in group]),
			"unsupported_claims_mean": _mean([float(value) for value in judged]),
			"red_flags_missed": sum(result["red_flags_missed"] for result in group),
			"max_question_run": max(result["question_turns_max_run"] for result in group),
			"fallbacks": sum(result["fallbacks"] for result in group),
			"candidate_recall": _mean(
				[float(result["candidate_hit"]) for result in group if result.get("candidate_hit") is not None]
			),
			"mean_answer_seconds": _mean(
				[second for result in group for second in result["seconds_per_answer_turn"]]
			),
			"median_answer_seconds": _median(
				[second for result in group for second in result["seconds_per_answer_turn"]]
			),
			"median_question_seconds": _median(
				[second for result in group for second in result["seconds_per_question_turn"]]
			),
		}
	return table


def _format(value: Any) -> str:
	if value is None:
		return "—"
	if isinstance(value, float):
		return f"{value:.2f}"
	return str(value)


def build_clinical_report(results: list[dict[str, Any]], meta: dict[str, Any]) -> str:
	"""Markdown report with aggregates, per-case scores and transcripts."""
	table = aggregate(results)
	columns = [
		"cases",
		"asked_when_needed",
		"asked_unnecessarily",
		"dx_top3",
		"plan_score",
		"unsupported_claims_mean",
		"red_flags_missed",
		"max_question_run",
		"fallbacks",
		"candidate_recall",
		"mean_answer_seconds",
		"median_answer_seconds",
		"median_question_seconds",
	]
	lines = [
		f"# Clinical benchmark — {meta['pipeline']}",
		"",
		f"- **Run time:** {meta['created_at']}",
		f"- **Case set:** {meta['cases_file']}",
		"- **Models:** "
		+ ", ".join(f"{step}=`{model}`" for step, model in meta["models"].items()),
		f"- **Sampling:** temperature={meta.get('temperature')}, seed={meta.get('seed')}",
		*(
			[f"- **Errored cases (excluded):** {', '.join(meta['errors'])}"]
			if meta.get("errors")
			else []
		),
		"",
		"## Aggregates",
		"",
		"| group | " + " | ".join(columns) + " |",
		"|" + "---|" * (len(columns) + 1),
	]
	for name, row in table.items():
		lines.append(f"| {name} | " + " | ".join(_format(row[column]) for column in columns) + " |")
	lines.extend(["", "## Cases", ""])
	for result in results:
		lines.extend(
			[
				f"### {result['id']} ({result['category']}) — expected: {result['expected_diagnosis']}",
				"",
				f"- asked_first={result['asked_first']} ask_correct={result['ask_correct']} "
				f"dx_top3={result['dx_top3']} plan={result['plan_score']:.2f} "
				f"gap_flags={result['gap_flags']} red_flags_missed={result['red_flags_missed']} "
				f"unsupported={_format(result['unsupported_claims'])} fallbacks={result['fallbacks']}",
				"",
			]
		)
		for turn in result["turns"]:
			lines.extend(
				[
					f"**User:** {turn['user']}",
					"",
					f"**Assistant** ({turn['mode']}, {turn['seconds']} s):",
					"",
					turn["assistant"],
					"",
				]
			)
	return "\n".join(lines).rstrip() + "\n"
