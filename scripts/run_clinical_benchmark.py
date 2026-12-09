"""Run the fixed clinical benchmark against the baseline or clinical pipeline.

Usage:
	python scripts/run_clinical_benchmark.py [--pipeline clinical|baseline]
		[--cases evaluation/cases/clinical-v1.json] [--only ID,...] [--output DIR]

Stop the API server first: the local vector store allows one process at a time.
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
	sys.path.insert(0, str(PROJECT_ROOT))

# Deterministic sampling for comparable runs (FR-032); explicit env values win.
os.environ.setdefault("LLM_TEMPERATURE", "0")
os.environ.setdefault("LLM_SEED", "42")
# Benchmark runs tolerate slow single calls; the API keeps the 120 s default.
os.environ.setdefault("OLLAMA_TIMEOUT", "600")

from config import settings  # noqa: E402
from src.clinical.pipeline import TurnResult, answer_turn, legacy_turn  # noqa: E402
from src.conversations.context import ConversationContext  # noqa: E402
from src.llm.ollama import OllamaUnavailableError  # noqa: E402
from src.evaluation.clinical_benchmark import (  # noqa: E402
	aggregate,
	build_clinical_report,
	load_clinical_cases,
	run_case,
)

DEFAULT_CASES = PROJECT_ROOT / "evaluation" / "cases" / "clinical-v1.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "evaluation" / "reports"
BASELINE_LIMIT = 5


def _turn_function(pipeline: str):
	def turn(question: str, context: ConversationContext) -> TurnResult:
		if pipeline == "baseline":
			return legacy_turn(question, context, include_sources=False, limit=BASELINE_LIMIT)
		return answer_turn(question, context, include_sources=False, limit=BASELINE_LIMIT)

	return turn


def main() -> None:
	parser = argparse.ArgumentParser(description="Run the fixed clinical benchmark.")
	parser.add_argument("--pipeline", choices=("clinical", "baseline"), default="clinical")
	parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
	parser.add_argument("--only", help="Comma-separated case ids to run")
	parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
	args = parser.parse_args()

	cases = load_clinical_cases(args.cases)
	if args.only:
		wanted = {item.strip() for item in args.only.split(",") if item.strip()}
		unknown = wanted - {case["id"] for case in cases}
		if unknown:
			parser.error(f"Unknown case id(s): {', '.join(sorted(unknown))}")
		cases = [case for case in cases if case["id"] in wanted]

	created_at = datetime.now().astimezone().isoformat(timespec="seconds")
	stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
	args.output.mkdir(parents=True, exist_ok=True)
	markdown_path = args.output / f"clinical-{args.pipeline}-{stamp}.md"
	json_path = markdown_path.with_suffix(".json")
	models = (
		{"answer": settings.GENERATION_MODEL}
		if args.pipeline == "baseline"
		else {
			"intake": settings.INTAKE_MODEL,
			"reasoning": settings.REASONING_MODEL,
			"answer": settings.ANSWER_MODEL,
		}
	)
	models["judge"] = settings.JUDGE_MODEL
	meta = {
		"pipeline": args.pipeline,
		"created_at": created_at,
		"cases_file": str(args.cases),
		"models": models,
		"temperature": settings.LLM_TEMPERATURE,
		"seed": settings.LLM_SEED,
		"errors": [],
		"total_cases": len(cases),
	}

	turn = _turn_function(args.pipeline)
	results = []

	def save() -> None:
		markdown_path.write_text(build_clinical_report(results, meta), encoding="utf-8")
		json_path.write_text(
			json.dumps(
				{"meta": meta, "aggregates": aggregate(results), "cases": results},
				indent=2,
				ensure_ascii=False,
			),
			encoding="utf-8",
		)

	save()  # an empty report up front, so progress viewers see the new run at once
	for index, case in enumerate(cases, start=1):
		print(f"[{index}/{len(cases)}] {case['id']} ({case['category']})...", flush=True)
		try:
			results.append(run_case(case, turn))
		except (OllamaUnavailableError, RuntimeError) as exc:
			# One failed case must not discard a long run; it is listed and excluded.
			print(f"  case failed: {exc}", flush=True)
			meta["errors"].append(case["id"])
		# Write partial reports so a long run can be inspected or resumed by hand.
		save()

	overall = aggregate(results).get("overall", {})
	print(f"Done: {len(results)} case(s), pipeline={args.pipeline}.")
	for key in ("asked_when_needed", "dx_top3", "plan_score", "red_flags_missed", "fallbacks"):
		print(f"  {key}: {overall.get(key)}")
	print(f"Report: {markdown_path}")
	print(f"Data:   {json_path}")


if __name__ == "__main__":
	main()
