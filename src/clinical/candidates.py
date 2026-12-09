"""Library-suggested candidate diagnoses (004 FR-002, FR-003, FR-007, FR-008).

The model only searches for diagnoses it already thought of, so a rare condition it does not
recall is never retrieved. Here the library itself proposes conditions: chapters whose text best
matches the case's clinical findings, kept when their title names a condition.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import PureWindowsPath

from src.llm.ollama import OllamaUnavailableError
from src.vector_db.indexer import search_chunks

logger = logging.getLogger(__name__)

DEFAULT_LIMIT = 5
SEARCH_LIMIT = 15

# StatPearls chapter-title prefixes that never name a condition (research R3).
_NON_CONDITION_PREFIXES = (
	"anatomy",
	"physiology",
	"histology",
	"embryology",
	"biochemistry",
	"neuroanatomy",
	"genetics,",
	"nursing",
)
# Words that mark procedures, techniques and tests rather than conditions.
_NON_CONDITION_WORDS = re.compile(
	r"\b(technique|techniques|procedure|procedures|injection|ultrasound|ultrasonography|imaging|"
	r"radiograph|radiography|anesthesia|block|surgery|placement|insertion|evaluation|assessment|"
	r"interpretation)\b",
	re.IGNORECASE,
)
_NON_CONDITION_FILES = {"toc.nxml"}
_POSSESSIVE = re.compile(r"['’]s\b")
_NON_WORD = re.compile(r"[^\w]+")


@dataclass(frozen=True)
class LibraryCandidate:
	"""A condition proposed by the library (data-model.md LibraryCandidate)."""

	name: str
	key: str
	source: str
	score: float


def normalize_name(name: str) -> str:
	"""Comparison key: lowercase, no possessive, punctuation as spaces, no leading "acute"."""
	text = _POSSESSIVE.sub("", name.casefold())
	text = " ".join(_NON_WORD.sub(" ", text).split())
	if text.startswith("acute ") and len(text) > len("acute "):
		text = text[len("acute ") :]
	return text


def is_condition_title(title: str, source: str = "") -> bool:
	"""Conservative filter: reject only titles that clearly are not a condition."""
	stripped = title.strip()
	if not stripped:
		return False
	if PureWindowsPath(source).name.casefold() in _NON_CONDITION_FILES:
		return False
	lowered = stripped.casefold()
	if lowered.startswith(_NON_CONDITION_PREFIXES):
		return False
	return not _NON_CONDITION_WORDS.search(stripped)


def suggest_candidates(
	findings: list[str],
	*,
	limit: int = DEFAULT_LIMIT,
	search_limit: int = SEARCH_LIMIT,
) -> list[LibraryCandidate]:
	"""Condition chapters that best match the findings; [] when nothing usable is found."""
	query = "; ".join(finding.strip() for finding in findings if finding.strip())
	if not query or limit <= 0:
		return []
	try:
		results = search_chunks(query, limit=search_limit)
	except OllamaUnavailableError:
		raise
	except Exception as exc:  # FR-009: a failed suggestion must not fail the answer
		logger.warning("Library candidate search failed; continuing without it: %s", exc)
		return []
	candidates: list[LibraryCandidate] = []
	seen: set[str] = set()
	for result in results:
		payload = result.get("payload") or {}
		title = str(payload.get("title") or "").strip()
		source = str(payload.get("source") or "")
		if not is_condition_title(title, source):
			continue
		key = normalize_name(title)
		if not key or key in seen:
			continue
		seen.add(key)
		candidates.append(LibraryCandidate(title, key, source, float(result.get("score") or 0.0)))
		if len(candidates) >= limit:
			break
	return candidates


# Words that say what kind of condition something is, not which one.
_GENERIC_WORDS = frozenset(
	"syndrome disease disorder infection toxicity deficiency chronic acute type of the and".split()
)


def matches_expected(names: list[str], expected: list[str]) -> bool:
	"""True if any name is an expected diagnosis or a synonym: equal keys, or the words of one
	contained in the other with at least one specific word ("Porphyria" ~ "acute intermittent
	porphyria"; a bare "Syndrome" matches nothing)."""
	expected_words = [set(normalize_name(term).split()) for term in expected if term.strip()]
	for name in names:
		words = set(normalize_name(name).split())
		for target in expected_words:
			shorter, longer = (words, target) if len(words) <= len(target) else (target, words)
			if shorter and shorter <= longer and shorter - _GENERIC_WORDS:
				return True
	return False
