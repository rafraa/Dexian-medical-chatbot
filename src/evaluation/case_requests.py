from typing import Any

from src.llm import ollama

# Case generation produces long structured JSON, so it gets more time than a chat reply.
CASE_REQUEST_TIMEOUT = 180


def request_case_json(system_prompt: str, user_prompt: str, topic_area: str) -> Any:
	"""Ask the model for a JSON case draft and decode it."""
	content = ollama.chat(
		[
			{"role": "system", "content": system_prompt},
			{"role": "user", "content": user_prompt},
		],
		response_format="json",
		timeout=CASE_REQUEST_TIMEOUT,
	)
	return ollama.parse_json_content(content, topic_area)
