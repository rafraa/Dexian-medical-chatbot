#!/usr/bin/env python3
"""SC-001 check: does the library suggest the right condition for the manual rare cases?

Uses the library at QDRANT_PATH. Stop the API server first (local Qdrant allows one process).
See specs/004-library-suggested-diagnoses/contracts/check-candidates-cli.md.
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
	sys.path.insert(0, str(PROJECT_ROOT))

from src.clinical.candidates import DEFAULT_LIMIT, matches_expected, suggest_candidates
from src.clinical.intake import assess_turn
from src.vector_db.qdrant_client import close_shared_client

DEFAULT_CASES = PROJECT_ROOT / "evaluation" / "cases" / "manual-rare.json"


def check_case(case: dict, *, live: bool, limit: int) -> bool:
	findings = case["clinical_findings"]
	origin = "stored"
	if live:
		record = assess_turn(case["text"], "", [])
		if record is not None and record.clinical_findings:
			findings, origin = record.clinical_findings, "live intake"
		else:
			origin = "stored (live intake failed)"
	print(f"== {case['id']}  (findings: {origin})")
	if live:
		print("  findings: " + "; ".join(findings))
	candidates = suggest_candidates(findings, limit=limit)
	for rank, candidate in enumerate(candidates, start=1):
		mark = "  <- expected" if matches_expected([candidate.name], case["expected"]) else ""
		print(f"  {rank}. {candidate.score:.3f} {candidate.name}{mark}")
	hit = matches_expected([candidate.name for candidate in candidates], case["expected"])
	print("  HIT" if hit else "  MISS")
	return hit


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
	parser.add_argument("--live", action="store_true", help="Restate findings with the real intake step (GPU).")
	parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
	args = parser.parse_args(argv)
	cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
	try:
		hits = sum(check_case(case, live=args.live, limit=args.limit) for case in cases)
	finally:
		close_shared_client()
	verdict = "PASS" if hits == len(cases) else "FAIL"
	print(f"Summary: {hits}/{len(cases)} cases hit (SC-001 {verdict})")
	return 0 if hits == len(cases) else 1


if __name__ == "__main__":
	sys.exit(main())
