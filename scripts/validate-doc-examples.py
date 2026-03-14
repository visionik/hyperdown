from __future__ import annotations

import re
import shlex
import subprocess
import sys
from pathlib import Path

DOC_FILES = [
    "docs/user-guide.md",
    "docs/contributor-guide.md",
    "docs/release-process.md",
]

REQUIRED_PHRASES: dict[str, list[str]] = {
    "docs/user-guide.md": [
        "## Core card syntax",
        "## Deck manifest options",
        "## URI linking and trust policy",
        "## Prompt and extract templates",
        "## Error cards and recovery actions",
        "## Troubleshooting",
    ],
    "docs/contributor-guide.md": [
        "## Architecture map",
        "## Runtime interfaces and contracts",
        "task check",
    ],
    "docs/release-process.md": [
        "## Versioning policy",
        "## Changelog policy",
        "## Release checklist",
    ],
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _extract_inline_code_snippets(markdown: str) -> list[str]:
    return re.findall(r"`([^`\n]+)`", markdown)


def _run_command(command: str, cwd: Path) -> str:
    args = shlex.split(command)
    if not args:
        raise RuntimeError("empty command")
    result = subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        stderr = result.stderr.strip()
        stdout = result.stdout.strip()
        details = stderr or stdout or "no output"
        raise RuntimeError(f"`{command}` failed: {details}")
    return result.stdout


def main() -> int:
    repo_root = _repo_root()
    failures: list[str] = []
    docs_commands: list[str] = []

    for rel_path in DOC_FILES:
        path = repo_root / rel_path
        if not path.exists():
            failures.append(f"missing documentation file: {rel_path}")
            continue

        content = path.read_text(encoding="utf-8")
        for phrase in REQUIRED_PHRASES.get(rel_path, []):
            if phrase not in content:
                failures.append(f"{rel_path} missing required section/text: {phrase}")

        for snippet in _extract_inline_code_snippets(content):
            if snippet.startswith(".venv/bin/hyperdown run "):
                docs_commands.append(snippet)

    if not docs_commands:
        failures.append("no runnable `.venv/bin/hyperdown run ...` examples found in docs")

    hyperdown_bin = repo_root / ".venv/bin/hyperdown"
    if docs_commands and not hyperdown_bin.exists():
        failures.append("missing .venv/bin/hyperdown; run `task setup` first")

    for command in docs_commands:
        if "--acp-mock" not in command:
            failures.append(f"docs run command must use --acp-mock: {command}")
            continue
        try:
            _run_command(command, repo_root)
        except RuntimeError as exc:
            failures.append(str(exc))

    if not (repo_root / "CHANGELOG.md").exists():
        failures.append("missing CHANGELOG.md")

    if failures:
        for item in failures:
            print(f"[docs-check] {item}", file=sys.stderr)
        return 1

    print(
        f"[docs-check] validated {len(DOC_FILES)} docs files and {len(docs_commands)} runnable examples"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
