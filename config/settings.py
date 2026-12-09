import os
from pathlib import Path

_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
if _ENV_FILE.is_file():
	for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
		line = line.strip()
		if not line or line.startswith("#") or "=" not in line:
			continue
		key, value = line.split("=", maxsplit=1)
		key = key.strip()
		value = value.strip()
		if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
			value = value[1:-1]
		if key:
			os.environ.setdefault(key, value)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "bge-m3")
GENERATION_MODEL = os.getenv("GENERATION_MODEL", "qwen3:8b")
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "10m")
# Per-step models for the clinical pipeline; each defaults to the main generation model.
INTAKE_MODEL = os.getenv("INTAKE_MODEL", GENERATION_MODEL)
REASONING_MODEL = os.getenv("REASONING_MODEL", GENERATION_MODEL)
ANSWER_MODEL = os.getenv("ANSWER_MODEL", GENERATION_MODEL)
JUDGE_MODEL = os.getenv("JUDGE_MODEL", GENERATION_MODEL)
# Optional sampling controls applied to every chat call (the benchmark sets them).
LLM_TEMPERATURE = os.getenv("LLM_TEMPERATURE", "")
LLM_SEED = os.getenv("LLM_SEED", "")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "120"))
# Context window for every chat call. Ollama's default (4096) truncates prompts with 12
# passages plus history. One value for all steps avoids model reloads between calls.
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
MAX_CONSECUTIVE_QUESTIONS = 2
CASE_PASSAGE_LIMIT = 12


def _flag(name: str, default: bool = False) -> bool:
	return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


# 004 (deferred): library-suggested candidate diagnoses and ranking by findings explained.
# Both were off-target in testing (specs/004-library-suggested-diagnoses/benchmark.md); kept
# for future rare-disease work and off by default.
LIBRARY_CANDIDATES = _flag("LIBRARY_CANDIDATES")
COVERAGE_RANKING = _flag("COVERAGE_RANKING")
EMBEDDING_DIMENSION = 1024
# Chunks per Ollama embedding request. 32 → 128 is ~2.3x faster on an RTX 3070; 384 crashed
# the embedding runner in testing, so stay well below that.
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "128"))
QDRANT_PATH = Path(os.getenv("QDRANT_PATH", "qdrant_data"))
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "dmd_medical_guidelines")
CHAT_DB_PATH = Path(os.getenv("CHAT_DB_PATH", "data/chat_history.sqlite3"))
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
