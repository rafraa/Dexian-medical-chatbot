"""Show a live progress bar for the running clinical benchmark.

Usage (in a second terminal, while the benchmark runs):
	python scripts/watch_benchmark.py

It only reads the partial report the benchmark writes after each case, so it uses no GPU
and does not disturb the run. Press Ctrl+C to stop watching.
"""

import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORTS = PROJECT_ROOT / "evaluation" / "reports"
CASES = PROJECT_ROOT / "evaluation" / "cases" / "clinical-v1.json"
BAR_WIDTH = 20
REFRESH_SECONDS = 5


def _latest_report() -> Path | None:
	reports = sorted(REPORTS.glob("clinical-*.json"), key=lambda path: path.stat().st_mtime)
	return reports[-1] if reports else None


def _read(path: Path) -> dict | None:
	try:
		return json.loads(path.read_text(encoding="utf-8"))
	except (OSError, json.JSONDecodeError):
		return None  # mid-write; try again on the next refresh


def _clock(seconds: float) -> str:
	minutes, secs = divmod(int(seconds), 60)
	hours, minutes = divmod(minutes, 60)
	return f"{hours}h{minutes:02d}m" if hours else f"{minutes}m{secs:02d}s"


def main() -> None:
	total = len(json.loads(CASES.read_text(encoding="utf-8"))["cases"])
	print("Watching the latest clinical benchmark (Ctrl+C to stop)...")
	last_width = 0
	while True:
		report = _latest_report()
		data = _read(report) if report else None
		if data:
			meta = data["meta"]
			total = meta.get("total_cases", total)
			done = len(data["cases"]) + len(meta.get("errors", []))
			started = datetime.fromisoformat(meta["created_at"])
			elapsed = (datetime.now(started.tzinfo) - started).total_seconds()
			filled = BAR_WIDTH * done // total
			bar = "#" * filled + "-" * (BAR_WIDTH - filled)
			eta = f"~{_clock(elapsed / done * (total - done))} left" if done else "ETA after 1st case"
			line = f"[{bar}] {done}/{total} | {_clock(elapsed)} elapsed | {eta}"
			if meta.get("errors"):
				line += f" | {len(meta['errors'])} failed"
			# Stay on one terminal row: a wrapped line cannot be overwritten with \r.
			width = shutil.get_terminal_size((80, 20)).columns - 1
			line = line[:width]
			sys.stdout.write("\r" + line.ljust(min(width, max(len(line), last_width))))
			sys.stdout.flush()
			last_width = len(line)
			if done >= total:
				print("\nFinished.")
				return
		time.sleep(REFRESH_SECONDS)


if __name__ == "__main__":
	try:
		main()
	except KeyboardInterrupt:
		print()
