import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hyperdown.cli import app


@pytest.mark.e2e
def test_cli_run_with_mock_adapter(tmp_path: Path) -> None:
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
        app,
        [
            "run",
            str(card_file),
            "--non-interactive",
            "--vars-file",
            str(vars_file),
            "--acp-mock",
            "--json",
        ],
    )
    assert result.exit_code == 0
    assert "Draft" in result.stdout


@pytest.mark.e2e
def test_cli_run_with_real_acp_endpoint_when_configured(tmp_path: Path) -> None:
    endpoint = os.getenv("HYPERDOWN_REAL_ACP_ENDPOINT")
    if not endpoint:
        pytest.skip("Set HYPERDOWN_REAL_ACP_ENDPOINT to run real ACP e2e test")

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
        app,
        [
            "run",
            str(card_file),
            "--non-interactive",
            "--vars-file",
            str(vars_file),
            "--acp-endpoint",
            endpoint,
            "--no-prefer-sdk",
            "--json",
        ],
    )
    assert result.exit_code == 0
    assert result.stdout.strip() != ""
