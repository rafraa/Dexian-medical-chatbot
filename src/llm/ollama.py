"""Single client for the local Ollama HTTP API."""

import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from config import settings
from config.settings import (
	EMBEDDING_MODEL,
	OLLAMA_BASE_URL,
	OLLAMA_KEEP_ALIVE,
)

DEFAULT_TIMEOUT = 120
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class OllamaUnavailableError(RuntimeError):
	"""Raised when the local Ollama service cannot be reached."""


def _post(path: str, payload: dict[str, Any], timeout: float) -> Any:
	request = Request(
		f"{OLLAMA_BASE_URL}{path}",
		data=json.dumps(payload).encode("utf-8"),
		headers={"Content-Type": "application/json"},
		method="POST",
	)
	try:
		with urlopen(request, timeout=timeout) as response:
			return json.loads(response.read().decode("utf-8"))
	except HTTPError as exc:
		detail = exc.read(1000).decode("utf-8", errors="replace").strip()
		raise RuntimeError(
			f"Ollama request to {path} failed (HTTP {exc.code}): {detail or exc.reason}"
		) from exc
	except (URLError, TimeoutError, ConnectionError) as exc:
		raise OllamaUnavailableError(
			f"Could not reach Ollama at {OLLAMA_BASE_URL}: {exc}"
		) from exc


def strip_thinking(text: str) -> str:
	"""Remove reasoning blocks that thinking models may emit before the answer."""
	return _THINK_BLOCK.sub("", text).strip()


def _sampling_options(options: dict[str, Any] | None) -> dict[str, Any]:
	"""Merge per-call options with the optional global temperature/seed settings."""
	merged: dict[str, Any] = {}
	if settings.OLLAMA_NUM_CTX:
		merged["num_ctx"] = settings.OLLAMA_NUM_CTX
	if settings.LLM_TEMPERATURE:
		merged["temperature"] = float(settings.LLM_TEMPERATURE)
	if settings.LLM_SEED:
		merged["seed"] = int(settings.LLM_SEED)
	merged.update(options or {})
	return merged


def chat(
	messages: list[dict[str, str]],
	*,
	model: str | None = None,
	think: bool | None = None,
	options: dict[str, Any] | None = None,
	response_format: str | dict[str, Any] | None = None,
	timeout: float | None = None,
) -> str:
	"""Send a non-streaming chat request and return the cleaned reply text."""
	payload: dict[str, Any] = {
		"model": model or settings.GENERATION_MODEL,
		"keep_alive": OLLAMA_KEEP_ALIVE,
		"stream": False,
		"messages": messages,
	}
	if think is not None:
		payload["think"] = think
	sampling = _sampling_options(options)
	if sampling:
		payload["options"] = sampling
	if response_format is not None:
		payload["format"] = response_format
	result = _post("/api/chat", payload, timeout or settings.OLLAMA_TIMEOUT)
	message = result.get("message") if isinstance(result, dict) else None
	content = message.get("content") if isinstance(message, dict) else None
	if not isinstance(content, str):
		raise RuntimeError("Ollama returned an empty or invalid answer.")
	content = strip_thinking(content)
	if not content:
		raise RuntimeError("Ollama returned an empty or invalid answer.")
	return content


def embed(texts: list[str], *, timeout: float = DEFAULT_TIMEOUT) -> list[list[float]]:
	"""Return the raw embedding list for one batch of texts."""
	result = _post(
		"/api/embed",
		{"model": EMBEDDING_MODEL, "input": texts, "keep_alive": OLLAMA_KEEP_ALIVE},
		timeout,
	)
	embeddings = result.get("embeddings") if isinstance(result, dict) else None
	if not isinstance(embeddings, list):
		raise RuntimeError("Ollama returned an invalid embedding response.")
	return embeddings


def parse_json_content(content: str, label: str) -> Any:
	"""Decode a JSON reply, naming what was being generated in the error."""
	try:
		return json.loads(content)
	except json.JSONDecodeError as exc:
		raise RuntimeError(f"Model did not return valid JSON for {label}: {exc}") from exc
