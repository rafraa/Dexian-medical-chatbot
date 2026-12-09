from functools import cache
from typing import Any

from fastapi import APIRouter, HTTPException, Response, status

from config.settings import CHAT_DB_PATH
from src.api.schemas import (
	AnswerResponse,
	ConversationDetail,
	ConversationMessage,
	ConversationMessageRequest,
	ConversationSummary,
	ConversationTurnResponse,
	CreateConversationRequest,
	QuestionRequest,
	SourceCitation,
)
from src.clinical.pipeline import NO_PASSAGES_ANSWER, TurnResult, answer_turn
from src.conversations.context import ConversationContext, prepare_conversation_context
from src.conversations.store import ConversationStore
from src.rag.generator import generate_grounded_answer
from src.rag.retriever import GuidelinePassage, retrieve_guidelines

__all__ = ["NO_PASSAGES_ANSWER", "router"]

router = APIRouter(prefix="/api")


@cache
def get_conversation_store() -> ConversationStore:
	"""One store per process, so the schema check runs once rather than per request."""
	return ConversationStore(CHAT_DB_PATH)


def _build_sources(passages: list[GuidelinePassage]) -> list[SourceCitation]:
	return [
		SourceCitation(id=f"S{index}", **passage)
		for index, passage in enumerate(passages, start=1)
	]


def _answer_turn(
	question: str,
	context: ConversationContext,
	request: ConversationMessageRequest,
) -> TurnResult:
	"""Run one turn through the clinical pipeline (intake → ask / urgent / answer)."""
	return answer_turn(
		question,
		context,
		include_sources=request.include_sources,
		limit=request.limit,
	)


def _turn_response(result: dict[str, dict[str, Any]]) -> ConversationTurnResponse:
	return ConversationTurnResponse(
		conversation=ConversationSummary(**result["conversation"]),
		user_message=ConversationMessage(**result["user_message"]),
		assistant_message=ConversationMessage(**result["assistant_message"]),
	)


def _store_arguments(turn: TurnResult, request: ConversationMessageRequest) -> dict[str, Any]:
	return {
		"answer": turn.answer,
		"sources": [source.model_dump() for source in _build_sources(turn.passages)],
		"sources_visible": request.include_sources,
		"context_summary": turn.summary,
		"summarized_through_message_id": turn.summarized_through_message_id,
	}


@router.post("/ask", response_model=AnswerResponse)
def ask_question(request: QuestionRequest) -> AnswerResponse:
	passages = retrieve_guidelines(request.question, limit=request.limit)
	if not passages:
		return AnswerResponse(answer=NO_PASSAGES_ANSWER, sources=[])
	answer = generate_grounded_answer(request.question, passages, include_sources=True)
	return AnswerResponse(answer=answer, sources=_build_sources(passages))


@router.post(
	"/conversations",
	response_model=ConversationSummary,
	status_code=status.HTTP_201_CREATED,
)
def create_conversation(
	request: CreateConversationRequest,
) -> ConversationSummary:
	conversation = get_conversation_store().create_conversation(request.title)
	return ConversationSummary(**conversation)


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations() -> list[ConversationSummary]:
	return [
		ConversationSummary(**conversation)
		for conversation in get_conversation_store().list_conversations()
	]


@router.get(
	"/conversations/{conversation_id}",
	response_model=ConversationDetail,
)
def read_conversation(conversation_id: str) -> ConversationDetail:
	conversation = get_conversation_store().get_conversation(conversation_id)
	if conversation is None:
		raise HTTPException(status_code=404, detail="Conversation not found.")
	return ConversationDetail(
		id=conversation["id"],
		title=conversation["title"],
		created_at=conversation["created_at"],
		updated_at=conversation["updated_at"],
		messages=conversation["messages"],
	)


@router.delete(
	"/conversations/{conversation_id}",
	status_code=status.HTTP_204_NO_CONTENT,
)
def remove_conversation(conversation_id: str) -> Response:
	if not get_conversation_store().delete_conversation(conversation_id):
		raise HTTPException(status_code=404, detail="Conversation not found.")
	return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
	"/conversations/{conversation_id}/messages",
	response_model=ConversationTurnResponse,
)
def send_conversation_message(
	conversation_id: str,
	request: ConversationMessageRequest,
) -> ConversationTurnResponse:
	store = get_conversation_store()
	state = store.get_context_state(conversation_id)
	if state is None:
		raise HTTPException(status_code=404, detail="Conversation not found.")

	context = prepare_conversation_context(
		state["messages"],
		state["summary"],
		state["summarized_through_message_id"],
	)
	turn = _answer_turn(request.question, context, request)
	try:
		result = store.append_exchange(
			conversation_id=conversation_id,
			question=request.question,
			**_store_arguments(turn, request),
		)
	except KeyError as exc:
		raise HTTPException(status_code=404, detail="Conversation not found.") from exc
	return _turn_response(result)


@router.post(
	"/conversations/{conversation_id}/messages/{message_id}/edit",
	response_model=ConversationTurnResponse,
)
def edit_conversation_message(
	conversation_id: str,
	message_id: int,
	request: ConversationMessageRequest,
) -> ConversationTurnResponse:
	store = get_conversation_store()
	state = store.get_context_state(conversation_id)
	if state is None:
		raise HTTPException(status_code=404, detail="Conversation not found.")

	target = next(
		(message for message in state["messages"] if message["id"] == message_id),
		None,
	)
	if target is None or target["role"] != "user":
		raise HTTPException(status_code=404, detail="User message not found.")

	# Rebuild context from scratch: the stored summary may include turns being replaced.
	previous_messages = [
		message for message in state["messages"] if message["id"] < message_id
	]
	context = prepare_conversation_context(previous_messages, "", 0)
	turn = _answer_turn(request.question, context, request)
	try:
		result = store.replace_exchange(
			conversation_id=conversation_id,
			message_id=message_id,
			question=request.question,
			**_store_arguments(turn, request),
		)
	except KeyError as exc:
		raise HTTPException(status_code=404, detail="User message not found.") from exc
	return _turn_response(result)
