import json

import scripts.check_candidates as script
from src.clinical.candidates import LibraryCandidate


def _write_cases(tmp_path):
	path = tmp_path / "cases.json"
	path.write_text(
		json.dumps(
			{
				"cases": [
					{"id": "a", "text": "t", "clinical_findings": ["f1"], "expected": ["Lemierre syndrome"]},
					{"id": "b", "text": "t", "clinical_findings": ["f2"], "expected": ["acute intermittent porphyria"]},
				]
			}
		),
		encoding="utf-8",
	)
	return path


def _candidate(name):
	return LibraryCandidate(name, name.casefold(), "x.nxml", 0.5)


def test_all_hits_exit_zero(monkeypatch, tmp_path, capsys) -> None:
	found = {"f1": [_candidate("Lemierre Syndrome")], "f2": [_candidate("Porphyria")]}
	monkeypatch.setattr(script, "suggest_candidates", lambda findings, limit: found[findings[0]])
	monkeypatch.setattr(script, "close_shared_client", lambda: None)

	assert script.main(["--cases", str(_write_cases(tmp_path))]) == 0
	assert "2/2 cases hit (SC-001 PASS)" in capsys.readouterr().out


def test_a_miss_exits_one(monkeypatch, tmp_path, capsys) -> None:
	monkeypatch.setattr(script, "suggest_candidates", lambda findings, limit: [_candidate("Lead Toxicity")])
	monkeypatch.setattr(script, "close_shared_client", lambda: None)

	assert script.main(["--cases", str(_write_cases(tmp_path))]) == 1
	assert "MISS" in capsys.readouterr().out
