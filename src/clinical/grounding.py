"""Code-enforced grounding for drug quantities in management plans (constitution: no unsupported doses)."""

import re

from src.clinical.intake import NOT_COVERED_TEXT, PLAN_SECTIONS
from src.rag.retriever import GuidelinePassage

# A number (or range) followed by a drug-quantity unit, e.g. "0.5–1 mg", "10 mL", "2 g", "5 units".
_QUANTITY = re.compile(
	r"(\d+(?:[.,]\d+)?)(?:\s*(?:[-–]|to)\s*(\d+(?:[.,]\d+)?))?\s*"
	r"(mg|mcg|µg|μg|g|ml|units?|iu)\b",
	re.IGNORECASE,
)
_UNIT_ALIASES = {"µg": "mcg", "μg": "mcg", "unit": "units"}


def _quantities(text: str) -> set[tuple[str, str]]:
	found: set[tuple[str, str]] = set()
	for low, high, unit in _QUANTITY.findall(text):
		unit = _UNIT_ALIASES.get(unit.lower(), unit.lower())
		for number in (low, high):
			if number:
				found.add((number.replace(",", "."), unit))
	return found


def _is_heading(line: str) -> bool:
	return line.lstrip().startswith("#")


def _plan_heading(line: str) -> bool:
	lowered = line.casefold()
	return _is_heading(line) and any(section.casefold() in lowered for section in PLAN_SECTIONS)


# Plan sections whose bullets name treatments; each bullet's key terms must appear in the excerpts.
TREATMENT_SECTIONS: tuple[str, ...] = (PLAN_SECTIONS[1], PLAN_SECTIONS[2], PLAN_SECTIONS[3])
_STOPWORDS = frozenset(
	"""about above after again against also always among another because been before being below
	between both cannot could does doing down during each either else even every further having here
	however into itself just like might more most much must need needed needs never once only other
	otherwise over rather same should since some such than that their them then there these they this
	those through under until upon very were what when where whether which while whom will with within
	without would your used using given consider considered recommended include including patient
	patients first line treatment treatments therapy option options alternative alternatives dose doses
	dosing based help helps reduce manage management condition symptoms symptom severe mild moderate
	case cases daily weekly hours days weeks months start started continue avoid needed only""".split()
)
_BOLD_HEAD = re.compile(r"^\s*(?:[-*]|\d+\.)\s*\*\*(.+?)\*\*")
_BULLET = re.compile(r"^\s*(?:[-*]|\d+\.)\s+")
_MIN_SHARE = 0.6


def _key_terms(text: str) -> list[str]:
	return [word for word in re.findall(r"[a-z][a-z\-]{3,}", text.casefold()) if word not in _STOPWORDS]


def _in_corpus(term: str, corpus: str) -> bool:
	return term in corpus or (term.endswith("s") and term[:-1] in corpus)


def _bullet_supported(line: str, corpus: str) -> bool:
	"""A bold-headed bullet needs every head term in the excerpts; others need most key terms."""
	head = _BOLD_HEAD.match(line)
	terms = _key_terms(head.group(1)) if head else []
	if terms:
		return all(_in_corpus(term, corpus) for term in terms)
	terms = _key_terms(line)
	if not terms:
		return True
	return sum(_in_corpus(term, corpus) for term in terms) / len(terms) >= _MIN_SHARE


def strip_unsupported_treatments(answer: str, passages: list[GuidelinePassage]) -> tuple[str, int]:
	"""Remove treatment-section bullets whose key terms are not in the excerpts.

	Applies to the first-line, alternatives and dosing sections only. A section left empty gets
	the "not covered" text. Returns the cleaned answer and the number of bullets removed.
	"""
	corpus = "\n".join(passage["text"] for passage in passages).casefold()
	checked = tuple(section.casefold() for section in TREATMENT_SECTIONS)
	output: list[str] = []
	removed = 0
	in_checked = False
	section_start = -1
	section_has_content = False

	def close_section() -> None:
		if in_checked and section_start >= 0 and not section_has_content:
			output.insert(section_start + 1, NOT_COVERED_TEXT)

	for line in answer.splitlines():
		if _is_heading(line):
			close_section()
			in_checked = any(section in line.casefold() for section in checked)
			output.append(line)
			section_start = len(output) - 1
			section_has_content = False
			continue
		if in_checked and _BULLET.match(line) and not _bullet_supported(line, corpus):
			removed += 1
			continue
		if in_checked and line.strip().strip("-*_ "):  # a "---" rule is not content
			section_has_content = True
		output.append(line)
	close_section()
	return "\n".join(output), removed


def strip_unsupported_quantities(answer: str, passages: list[GuidelinePassage]) -> tuple[str, int]:
	"""Remove plan lines whose drug quantities do not appear in the excerpts.

	Only lines inside the management-plan sections are checked, so the user's own reported
	values (e.g. in the diagnosis discussion) are left alone. A plan section left empty gets
	the "not covered" text. Returns the cleaned answer and the number of lines removed.
	"""
	supported = _quantities("\n".join(passage["text"] for passage in passages))
	output: list[str] = []
	removed = 0
	in_plan = False
	section_start = -1
	section_has_content = False

	def close_section() -> None:
		if in_plan and section_start >= 0 and not section_has_content:
			output.insert(section_start + 1, NOT_COVERED_TEXT)

	for line in answer.splitlines():
		if _is_heading(line):
			close_section()
			in_plan = _plan_heading(line)
			output.append(line)
			section_start = len(output) - 1
			section_has_content = False
			continue
		if in_plan:
			quantities = _quantities(line)
			if quantities and not quantities <= supported:
				removed += 1
				continue
			if line.strip():
				section_has_content = True
		output.append(line)
	close_section()
	return "\n".join(output), removed


# FR-035: an urgent reply must not also tell the user to wait a day or more.
URGENT_FOLLOW_UP_TEXT = (
	"- Follow the urgent advice above; further follow-up is arranged after you have been assessed."
)
_DEFERRAL = re.compile(
	r"\b(?:tomorrow|next week|a few days|a couple of days|several days|in a week|within a week)\b"
	r"|\b\d+\s*(?:(?:[-–]|to)\s*\d+\s*)?(?:days?|weeks?|months?)\b",
	re.IGNORECASE,
)
_HOURS = re.compile(r"\b(\d+)\s*(?:(?:[-–]|to)\s*\d+\s*)?hours?\b", re.IGNORECASE)
_DAY_IN_HOURS = 24


def _defers_care(line: str) -> bool:
	if _DEFERRAL.search(line):
		return True
	return any(int(hours) >= _DAY_IN_HOURS for hours in _HOURS.findall(line))


def strip_deferred_care(answer: str) -> tuple[str, int]:
	"""Remove plan bullets that defer care by a day or more, for urgent replies (FR-035).

	Only bullets under plan-section headings are checked. A plan section left empty points
	back to the urgent advice. Returns the cleaned answer and the number of bullets removed.
	"""
	output: list[str] = []
	removed = 0
	in_plan = False
	section_start = -1
	section_has_content = False

	def close_section() -> None:
		if in_plan and section_start >= 0 and not section_has_content:
			output.insert(section_start + 1, URGENT_FOLLOW_UP_TEXT)

	for line in answer.splitlines():
		if _is_heading(line):
			close_section()
			in_plan = _plan_heading(line)
			output.append(line)
			section_start = len(output) - 1
			section_has_content = False
			continue
		if in_plan and _BULLET.match(line) and _defers_care(line):
			removed += 1
			continue
		if in_plan and line.strip().strip("-*_ "):
			section_has_content = True
		output.append(line)
	close_section()
	return "\n".join(output), removed
