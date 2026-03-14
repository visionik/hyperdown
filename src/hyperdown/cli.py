from __future__ import annotations

import json

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from hyperdown.acp import build_acp_adapter
from hyperdown.execution import build_engine, parse_var_args, parse_vars_file

app = typer.Typer(help="Hyperdown CLI", no_args_is_help=True)
console = Console()


@app.callback()
def root() -> None:
    """Hyperdown command group."""


@app.command()
def run(
    entry: str = typer.Argument(
        ...,
        help="Markdown card file (.hd.md) with optional YAML front matter",
    ),
    vars_file: str | None = typer.Option(None, "--vars-file", help="YAML/JSON vars file"),
    var: list[str] = typer.Option(None, "--var", help="Inline var KEY=VALUE (repeatable)"),
    non_interactive: bool = typer.Option(False, "--non-interactive", help="Disable prompts"),
    acp_mock: bool = typer.Option(False, "--acp-mock", help="Use mock ACP adapter"),
    acp_endpoint: str | None = typer.Option(None, "--acp-endpoint", help="ACP HTTP endpoint"),
    prefer_sdk: bool = typer.Option(True, "--prefer-sdk/--no-prefer-sdk"),
    acp_agent_command: str | None = typer.Option(
        None,
        "--acp-agent-command",
        help="ACP SDK agent process command (e.g. python)",
    ),
    acp_agent_arg: list[str] = typer.Option(
        None,
        "--acp-agent-arg",
        help="ACP SDK agent command argument (repeatable)",
    ),
    expr_enabled: bool | None = typer.Option(
        None,
        "--expr-enabled/--no-expr-enabled",
        help="Override manifest expr extraction policy",
    ),
    max_execution_hops: int | None = typer.Option(None, "--max-execution-hops"),
    retry_limit: int | None = typer.Option(None, "--retry-limit"),
    error_hop_limit: int | None = typer.Option(None, "--error-hop-limit"),
    json_output: bool = typer.Option(False, "--json", help="Print final vars as JSON"),
) -> None:
    vars_from_file = parse_vars_file(vars_file)
    vars_from_args = parse_var_args(var or [])
    merged_vars = {}
    merged_vars.update(vars_from_file)
    merged_vars.update(vars_from_args)

    adapter = build_acp_adapter(
        use_mock=acp_mock,
        prefer_sdk=prefer_sdk,
        http_endpoint=acp_endpoint,
        sdk_agent_command=acp_agent_command,
        sdk_agent_args=acp_agent_arg or [],
    )
    engine = build_engine(
        adapter=adapter,
        manifest_entry=entry,
        console=console,
        interactive=not non_interactive,
        initial_vars=merged_vars,
        max_execution_hops=max_execution_hops,
        retry_limit=retry_limit,
        error_hop_limit=error_hop_limit,
        expr_enabled=expr_enabled,
    )

    try:
        state = engine.run(entry=entry, vars_override=merged_vars)
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        guidance = "Use --var KEY=VALUE or remove --non-interactive to provide missing inputs."
        if "Missing required input variable" not in message:
            guidance = (
                "Review the card reference and manifest settings, "
                "then re-run with --acp-mock for isolation."
            )
        console.print(
            Panel(
                f"{message}\n{guidance}",
                title="Execution Error",
            )
        )
        raise typer.Exit(code=1) from exc
    if json_output:
        console.print(json.dumps(state.vars, indent=2, ensure_ascii=False))
        return
    _render_vars_table(state.vars)


def _render_vars_table(vars_data: dict[str, str]) -> None:
    table = Table(title="Hyperdown Session Variables")
    table.add_column("Variable")
    table.add_column("Value")
    for key in sorted(vars_data.keys()):
        table.add_row(key, vars_data[key])
    console.print(table)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
