#!/usr/bin/env python3
import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
	sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import QDRANT_PATH
from src.vector_db.indexer import index_file, index_files
from src.vector_db.qdrant_client import get_qdrant_client

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".nxml", ".xml", ".html", ".htm"}
MANIFEST_NAME = "index-manifest.jsonl"
DEFAULT_SAMPLE = 50
# Files embedded together so Ollama's batches are full (a StatPearls chapter is ~23 chunks).
FILES_PER_GROUP = 6

# Set by --sample so callers and tests can read the numbers (data-model.md SampleEstimate).
last_sample_estimate: dict[str, float] | None = None


def iter_supported_files(root: Path):
	for path in sorted(root.rglob("*")):
		if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
			yield path


def _clock(seconds: float) -> str:
	seconds = int(round(seconds))
	return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def progress_line(done: int, total: int, name: str, chunks: int, *, elapsed: float) -> str:
	"""One progress line, with the ETA taken from the running average per file."""
	eta = elapsed / done * (total - done) if done else 0.0
	return f"[{done}/{total}] {name}: {chunks} chunks | elapsed {_clock(elapsed)} | ETA {_clock(eta)}"


def _read_manifest(path: Path) -> set[str]:
	if not path.exists():
		return set()
	done: set[str] = set()
	for line in path.read_text(encoding="utf-8").splitlines():
		if line.strip():
			done.add(json.loads(line)["file"])
	return done


def _groups(files: list[Path], size: int = FILES_PER_GROUP):
	for start in range(0, len(files), size):
		yield files[start : start + size]


def index_group(
	group: list[Path], jurisdiction: str, client, replace_existing: bool
) -> list[tuple[Path, int | Exception]]:
	"""Index a group in one embedding pass; on failure, retry file by file to isolate it."""
	try:
		counts = index_files(
			[str(path) for path in group], jurisdiction, client, replace_existing=replace_existing
		)
		return list(zip(group, counts, strict=True))
	except Exception:  # one bad chapter must not stop a multi-hour build
		results: list[tuple[Path, int | Exception]] = []
		for path in group:
			try:
				results.append(
					(path, index_file(str(path), jurisdiction, client=client, replace_existing=replace_existing))
				)
			except Exception as exc:
				results.append((path, exc))
		return results


def run_sample(files: list[Path], size: int, jurisdiction: str) -> dict[str, float]:
	"""Index the first `size` files into a throwaway library and estimate the full run."""
	global last_sample_estimate
	sample = files[:size]
	temp_dir = Path(tempfile.mkdtemp(prefix="dmd-index-sample-"))
	client = get_qdrant_client(temp_dir)
	chunks = 0
	try:
		started = time.monotonic()
		for group in _groups(sample):
			for _path, result in index_group(group, jurisdiction, client, replace_existing=False):
				if isinstance(result, Exception):
					raise result
				chunks += result
		seconds = time.monotonic() - started
	finally:
		client.close()
		shutil.rmtree(temp_dir, ignore_errors=True)
	per_file = seconds / len(sample) if sample else 0.0
	estimate = {
		"files": len(sample),
		"chunks": chunks,
		"seconds": round(seconds, 1),
		"seconds_per_file": round(per_file, 3),
		"total_files": len(files),
		"estimated_total_seconds": round(per_file * len(files), 1),
	}
	last_sample_estimate = estimate
	print(
		f"Sample: {estimate['files']} files, {chunks} chunks in {_clock(seconds)} "
		f"({per_file:.2f} s per file).\n"
		f"Estimated full run for {len(files)} files: {_clock(estimate['estimated_total_seconds'])}."
	)
	return estimate


def main() -> None:
	parser = argparse.ArgumentParser(
		description="Index all supported text-based documents into the local Qdrant vector store."
	)
	parser.add_argument("folder", type=Path, help="Folder containing the documents to ingest")
	parser.add_argument("--jurisdiction", required=True, choices=["EG", "EU", "US"])
	parser.add_argument(
		"--limit", type=int, default=0, help="Optional limit for testing. Use 0 to process all files."
	)
	parser.add_argument(
		"--fresh",
		action="store_true",
		help="The target library is new: skip removing each file's previous chunks (much faster).",
	)
	parser.add_argument(
		"--resume",
		action="store_true",
		help=f"Skip files already listed in the library's {MANIFEST_NAME}.",
	)
	parser.add_argument(
		"--sample",
		type=int,
		nargs="?",
		const=DEFAULT_SAMPLE,
		default=0,
		help=f"Time the first N files (default {DEFAULT_SAMPLE}) in a temporary library and estimate the full run.",
	)
	args = parser.parse_args()

	root = args.folder
	if not root.exists():
		raise FileNotFoundError(f"Folder does not exist: {root}")

	files = list(iter_supported_files(root))
	if args.limit > 0:
		files = files[: args.limit]
	if not files:
		print(f"No supported files found under {root}.")
		return

	if args.sample:
		run_sample(files, args.sample, args.jurisdiction)
		return

	library = Path(QDRANT_PATH)
	manifest = library / MANIFEST_NAME
	already_done = _read_manifest(manifest) if args.resume else set()
	todo = [path for path in files if path.name not in already_done]

	report = {"found": len(files), "indexed": 0, "skipped_empty": 0, "failed": 0,
		"resumed_skipped": len(files) - len(todo), "total_chunks": 0}
	failures: list[str] = []
	started = time.monotonic()
	# Local Qdrant loads the whole collection on open, so share one client for the run.
	client = get_qdrant_client()
	try:
		library.mkdir(parents=True, exist_ok=True)
		with manifest.open("a", encoding="utf-8") as log:
			done = 0
			for group in _groups(todo):
				group_started = time.monotonic()
				results = index_group(group, args.jurisdiction, client, replace_existing=not args.fresh)
				per_file_seconds = (time.monotonic() - group_started) / len(group)
				for path, result in results:
					done += 1
					if isinstance(result, Exception):
						report["failed"] += 1
						failures.append(f"{path.name}: {result}")
						print(f"[{done}/{len(todo)}] {path.name}: FAILED ({result})")
						continue
					report["total_chunks"] += result
					report["indexed" if result else "skipped_empty"] += 1
					log.write(json.dumps({
						"file": path.name,
						"chunks": result,
						"seconds": round(per_file_seconds, 2),
					}) + "\n")
					log.flush()
					print(progress_line(done, len(todo), path.name, result, elapsed=time.monotonic() - started))
	finally:
		client.close()

	report["seconds"] = round(time.monotonic() - started, 1)
	print("Finished. " + ", ".join(f"{key.replace('_', ' ')}: {value}" for key, value in report.items()))
	for failure in failures:
		print(f"  {failure}")


if __name__ == "__main__":
	main()
