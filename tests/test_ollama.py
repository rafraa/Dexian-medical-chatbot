import json
from io import BytesIO

import src.llm.ollama as ollama


def _capture(monkeypatch) -> list:
	requests: list = []

	def fake_urlopen(request, timeout):
		requests.append(request)
		return BytesIO(json.dumps({"message": {"content": "ok"}}).encode())

	monkeypatch.setattr(ollama, "urlopen", fake_urlopen)
	monkeypatch.setattr(ollama.settings, "LLM_TEMPERATURE", "")
	monkeypatch.setattr(ollama.settings, "LLM_SEED", "")
	monkeypatch.setattr(ollama.settings, "OLLAMA_NUM_CTX", 0)
	return requests


def test_chat_forwards_model_think_and_options(monkeypatch) -> None:
	requests = _capture(monkeypatch)

	ollama.chat(
		[{"role": "user", "content": "hi"}],
		model="qwen3:4b",
		think=True,
		options={"temperature": 0},
		response_format="json",
	)

	body = json.loads(requests[0].data.decode())
	assert body["model"] == "qwen3:4b"
	assert body["think"] is True
	assert body["options"] == {"temperature": 0}
	assert body["format"] == "json"


def test_chat_omits_think_and_options_by_default(monkeypatch) -> None:
	requests = _capture(monkeypatch)

	ollama.chat([{"role": "user", "content": "hi"}])

	body = json.loads(requests[0].data.decode())
	assert body["model"] == ollama.settings.GENERATION_MODEL
	assert "think" not in body
	assert "options" not in body


def test_chat_applies_global_sampling_settings(monkeypatch) -> None:
	requests = _capture(monkeypatch)
	monkeypatch.setattr(ollama.settings, "LLM_TEMPERATURE", "0")
	monkeypatch.setattr(ollama.settings, "LLM_SEED", "42")

	ollama.chat([{"role": "user", "content": "hi"}], options={"seed": 7})

	body = json.loads(requests[0].data.decode())
	assert body["options"] == {"temperature": 0.0, "seed": 7}


def test_chat_sets_context_window(monkeypatch) -> None:
	requests = _capture(monkeypatch)
	monkeypatch.setattr(ollama.settings, "OLLAMA_NUM_CTX", 8192)

	ollama.chat([{"role": "user", "content": "hi"}])

	assert json.loads(requests[0].data.decode())["options"] == {"num_ctx": 8192}
