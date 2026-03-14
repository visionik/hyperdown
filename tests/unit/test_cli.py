from __future__ import annotations

from pathlib import Path

from rich.console import Console
from typer.testing import CliRunner

import hyperdown.cli as cli_module


def test_render_vars_table_outputs_expected_content() -> None:
    test_console = Console(record=True)
    original_console = cli_module.console
    try:
        cli_module.console = test_console
        cli_module._render_vars_table({"A": "1", "B": "2"})
        rendered = test_console.export_text()
        assert "Hyperdown Session" in rendered
        assert "Variables" in rendered
        assert "A" in rendered
        assert "B" in rendered
    finally:
        cli_module.console = original_console


def test_main_invokes_app_callable(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    called = {"value": False}

    def _fake_app() -> None:
        called["value"] = True

    monkeypatch.setattr(cli_module, "app", _fake_app)
    cli_module.main()
    assert called["value"] is True


def test_cli_run_non_json_output(tmp_path: Path) -> None:
    card_file = tmp_path / "single.md"
    card_file.write_text(
        """
# Card: Main
[Topic](:?Topic)
[Draft](:!Draft)
```prompt
Write about {{Topic}}.
```
""".strip(),
        encoding="utf-8",
    )
    vars_file = tmp_path / "vars.yaml"
    vars_file.write_text("Topic: Hyperdown", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        cli_module.app,
        [
            "run",
            str(card_file),
            "--non-interactive",
            "--vars-file",
            str(vars_file),
            "--acp-mock",
        ],
    )
    assert result.exit_code == 0
    assert "Hyperdown Session Variables" in result.stdout


def test_cli_run_outputs_actionable_error_on_failure(tmp_path: Path) -> None:
    card_file = tmp_path / "single.md"
    card_file.write_text(
        """
# Card: Main
[Topic](:?Topic)
[Draft](:!Draft)
```prompt
Write about {{Topic}}.
```
""".strip(),
        encoding="utf-8",
    )

    runner = CliRunner()
    result = runner.invoke(
        cli_module.app,
        [
            "run",
            str(card_file),
            "--non-interactive",
            "--acp-mock",
        ],
    )
    assert result.exit_code == 1
    assert "Execution Error" in result.stdout
    assert "Missing required input variable" in result.stdout
    assert "Use --var KEY=VALUE or remove --non-interactive" in result.stdout
