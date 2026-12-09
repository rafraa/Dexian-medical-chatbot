import json
from pathlib import Path

import pytest

import scripts.index_supported_documents as script


class Client:
	def __init__(self):
		self.closed = False

	def close(self):
		self.closed = True


@pytest.fixture
def chapters(tmp_path: Path) -> Path:
	folder = tmp_path / "nxml"
	folder.mkdir()
	for name in ("a.nxml", "b.nxml", "c.nxml"):
		(folder / name).write_text("<article/>", encoding="utf-8")
	return folder


@pytest.fixture
def library(tmp_path, monkeypatch) -> Path:
	path = tmp_path / "library"
	monkeypatch.setattr(script, "QDRANT_PATH", path)
	monkeypatch.setattr(script, "get_qdrant_client", lambda path=None: Client())
	return path


def _run(monkeypatch, *args: str) -> None:
	monkeypatch.setattr("sys.argv", ["index", *args, "--jurisdiction", "US"])
	script.main()


def test_fresh_run_skips_delete_and_writes_manifest(monkeypatch, chapters, library) -> None:
	calls = []
	monkeypatch.setattr(
		script,
		"index_files",
		lambda paths, jurisdiction, client, replace_existing: calls.extend([replace_existing] * len(paths))
		or [2] * len(paths),
	)

	_run(monkeypatch, str(chapters), "--fresh")

	assert calls == [False, False, False]
	lines = [json.loads(line) for line in (library / script.MANIFEST_NAME).read_text().splitlines()]
	assert [entry["file"] for entry in lines] == ["a.nxml", "b.nxml", "c.nxml"]
	assert all(entry["chunks"] == 2 and entry["seconds"] >= 0 for entry in lines)


def test_resume_skips_files_already_in_manifest(monkeypatch, chapters, library) -> None:
	library.mkdir()
	(library / script.MANIFEST_NAME).write_text(
		json.dumps({"file": "a.nxml", "chunks": 2, "seconds": 1.0}) + "\n", encoding="utf-8"
	)
	seen = []
	monkeypatch.setattr(
		script,
		"index_files",
		lambda paths, jurisdiction, client, replace_existing: seen.extend(Path(p).name for p in paths)
		or [1] * len(paths),
	)

	_run(monkeypatch, str(chapters), "--resume")

	assert seen == ["b.nxml", "c.nxml"]
	assert len((library / script.MANIFEST_NAME).read_text().splitlines()) == 3


def test_failed_file_is_reported_and_not_in_manifest(monkeypatch, chapters, library, capsys) -> None:
	def index_group(paths, jurisdiction, client, replace_existing):
		if any(Path(p).name == "b.nxml" for p in paths):
			raise RuntimeError("bad file")
		return [1] * len(paths)

	def index_one(path, jurisdiction, client, replace_existing):
		return index_group([path], jurisdiction, client, replace_existing)[0]

	monkeypatch.setattr(script, "index_files", index_group)
	monkeypatch.setattr(script, "index_file", index_one)

	_run(monkeypatch, str(chapters))

	out = capsys.readouterr().out
	assert "failed: 1" in out and "b.nxml: bad file" in out
	files = [json.loads(line)["file"] for line in (library / script.MANIFEST_NAME).read_text().splitlines()]
	assert files == ["a.nxml", "c.nxml"]


def test_progress_line_shows_count_elapsed_and_eta() -> None:
	line = script.progress_line(2, 4, "b.nxml", 7, elapsed=120.0)
	assert line == "[2/4] b.nxml: 7 chunks | elapsed 00:02:00 | ETA 00:02:00"


def test_sample_estimates_full_run_and_removes_temporary_library(monkeypatch, chapters, library, capsys) -> None:
	opened = []

	def make_client(path=None):
		opened.append(path)
		return Client()

	monkeypatch.setattr(script, "get_qdrant_client", make_client)
	monkeypatch.setattr(
		script, "index_files", lambda paths, jurisdiction, client, replace_existing: [3] * len(paths)
	)
	clock = iter([0.0, 10.0])
	monkeypatch.setattr(script.time, "monotonic", lambda: next(clock))

	_run(monkeypatch, str(chapters), "--sample", "2")

	estimate = script.last_sample_estimate
	assert estimate["files"] == 2 and estimate["chunks"] == 6
	assert estimate["seconds_per_file"] == 5.0
	assert estimate["total_files"] == 3
	assert estimate["estimated_total_seconds"] == 15.0
	# The sample never touches the real library.
	assert opened and opened[0] != library and not Path(opened[0]).exists()
	assert not library.exists()
	assert "Estimated full run" in capsys.readouterr().out
