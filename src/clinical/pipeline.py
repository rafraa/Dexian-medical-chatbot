"""One conversation turn: intake → ask / urgent / answer, with a single-step fallback."""

import logging
from dataclasses import dataclass, field
from typing import Literal

from config import settings
from src.clinical.candidates import LibraryCandidate, suggest_candidates
from src.clinical.differential import DifferentialEntry, build_differential
from src.clinical.grounding import (
	strip_deferred_care,
	strip_unsupported_quantities,
	strip_unsupported_treatments,
)
from src.clinical.intake import CaseRecord, assess_turn, compose_questions, urgent_line
from src.conversations.context import ConversationContext, build_retrieval_query
from src.llm.ollama import OllamaUnavailableError
from src.rag.generator import (
	generate_case_answer,
	generate_grounded_answer,
	summarize_conversation,
)
from src.rag.retriever import GuidelinePassage, retrieve_for_case, retrieve_guidelines

logger = logging.getLogger(__name__)

NO_PASSAGES_ANSWER = (
	"I couldn't find a relevant passage in the indexed medical references, so I can't "
	"give a source-grounded answer. Could you add a little more detail?"
)

Mode = Literal["ask", "answer", "urgent", "fallback", "no_passages"]


@dataclass(frozen=True)
class TurnResult:
	"""Outcome of one turn (data-model.md TurnResult)."""

	answer: str
	passages: list[GuidelinePassage]
	summary: str
	summarized_through_message_id: int
	mode: Mode
	record: CaseRecord | None = None
	differential: list[DifferentialEntry] = field(default_factory=list)
	library_candidates: list[LibraryCandidate] = field(default_factory=list)


def _legacy_answer(
	question: str,
	context: ConversationContext,
	summary: str,
	*,
	include_sources: bool,
	limit: int,
) -> tuple[str, list[GuidelinePassage], Mode]:
	"""Today's single-step behaviour: one search, one grounded answer (spec FR-016)."""
	passages = retrieve_guidelines(
		build_retrieval_query(question, summary, context.history),
		limit=limit,
	)
	if not passages:
		return NO_PASSAGES_ANSWER, [], "no_passages"
	answer = generate_grounded_answer(
		question,
		passages,
		history=context.history,
		conversation_summary=summary,
		include_sources=include_sources,
	)
	return answer, passages, "fallback"


def legacy_turn(
	question: str,
	context: ConversationContext,
	*,
	include_sources: bool,
	limit: int,
) -> TurnResult:
	"""The pre-feature single-step turn, kept runnable as the benchmark baseline (FR-033)."""
	summary = context.summary
	if context.older_messages:
		summary = summarize_conversation(summary, context.older_messages)
	answer, passages, mode = _legacy_answer(
		question, context, summary, include_sources=include_sources, limit=limit
	)
	return TurnResult(
		answer=answer,
		passages=passages,
		summary=summary,
		summarized_through_message_id=context.summarized_through_message_id,
		mode="answer" if mode == "fallback" else mode,
	)


def answer_turn(
	question: str,
	context: ConversationContext,
	*,
	include_sources: bool,
	limit: int,
) -> TurnResult:
	"""Run one conversation turn through the clinical pipeline."""
	summary = context.summary
	if context.older_messages:
		summary = summarize_conversation(summary, context.older_messages)

	def result(
		answer: str,
		passages: list[GuidelinePassage],
		mode: Mode,
		record: CaseRecord | None = None,
		differential: list[DifferentialEntry] | None = None,
	) -> TurnResult:
		return TurnResult(
			answer=answer,
			passages=passages,
			summary=summary,
			summarized_through_message_id=context.summarized_through_message_id,
			mode=mode,
			record=record,
			differential=differential or [],
			library_candidates=candidates,
		)

	candidates: list[LibraryCandidate] = []
	record = assess_turn(question, summary, context.history)
	if record is None:
		logger.info("Pipeline fallback: intake unavailable for this turn.")
		answer, passages, mode = _legacy_answer(
			question, context, summary, include_sources=include_sources, limit=limit
		)
		return result(answer, passages, mode)

	if record.decision == "ask":
		return result(compose_questions(record), [], "ask", record)

	differential: list[DifferentialEntry] = []
	if record.query_type == "personal_case":
		# 004 (off by default): the library proposes conditions the model may not recall.
		if settings.LIBRARY_CANDIDATES:
			candidates = suggest_candidates(record.clinical_findings)
		differential = build_differential(record, candidates).entries
	passages = retrieve_for_case(
		record.summary or question,
		[entry.name for entry in differential],
		settings.CASE_PASSAGE_LIMIT,
	)
	prefix = f"{urgent_line(record)}\n\n" if record.decision == "urgent" else ""
	if not passages:
		return result(prefix + NO_PASSAGES_ANSWER, [], "no_passages", record, differential)

	try:
		answer = generate_case_answer(
			question,
			record,
			differential,
			passages,
			history=context.history,
			summary=summary,
			include_sources=include_sources,
		)
	except OllamaUnavailableError:
		raise
	except RuntimeError as exc:
		# Partial failure: keep the urgent line, fall back to the single-step answer.
		logger.warning("Case answer failed; falling back: %s", exc)
		answer, passages, mode = _legacy_answer(
			question, context, summary, include_sources=include_sources, limit=limit
		)
		return result(prefix + answer, passages, mode, record, differential)
	answer, removed = strip_unsupported_quantities(answer, passages)
	if removed:
		logger.info("Removed %d plan line(s) with drug quantities not in the excerpts.", removed)
	answer, removed = strip_unsupported_treatments(answer, passages)
	if removed:
		logger.info("Removed %d treatment bullet(s) whose terms are not in the excerpts.", removed)
	if record.decision == "urgent":
		answer, removed = strip_deferred_care(answer)
		if removed:
			logger.info("Removed %d plan bullet(s) that deferred care in an urgent reply.", removed)
	if record.decision == "urgent" and record.questions:
		prefix = f"{prefix}{record.questions[0]}\n\n"
	mode: Mode = "urgent" if record.decision == "urgent" else "answer"
	return result(prefix + answer, passages, mode, record, differential)
