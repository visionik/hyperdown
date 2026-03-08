from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Usage: check-coverage.py <coverage-json-path> <threshold>")

    coverage_path = Path(sys.argv[1])
    threshold = float(sys.argv[2])
    payload = json.loads(coverage_path.read_text(encoding="utf-8"))
    files = payload.get("files", {})

    failing: list[tuple[str, float]] = []
    for file_path, file_data in files.items():
        if not str(file_path).startswith("src/hyperdown/"):
            continue
        summary = file_data.get("summary", {})
        percent = float(summary.get("percent_covered", 0.0))
        if percent < threshold:
            failing.append((str(file_path), percent))

    if failing:
        formatted = ", ".join(f"{path}={pct:.2f}%" for path, pct in failing)
        raise SystemExit(f"Per-module coverage below {threshold:.0f}%: {formatted}")


if __name__ == "__main__":
    main()
