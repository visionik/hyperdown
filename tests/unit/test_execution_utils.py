from __future__ import annotations

from pathlib import Path

import pytest
from rich.console import Console

from hyperdown.acp import MockACPAdapter
from hyperdown.execution import (
    EngineConfig,
    HyperdownEngine,
    build_engine,
    load_manifest_or_default,
    parse_var_args,
    parse_vars_file,
)
from hyperdown.lua_runtime import LuaHookRuntime
from hyperdown.models import Card, Cell, SessionState, URITrustPolicy
from hyperdown.resolver import URIResolver


def test_parse_var_args_valid_and_invalid() -> None:
    assert parse_var_args(["A=1", "B=2"]) == {"A": "1", "B": "2"}
    with pytest.raises(ValueError):
        parse_var_args(["broken"])


def test_parse_vars_file_and_manifest_loading(tmp_path: Path) -> None:
    vars_path = tmp_path / "vars.yaml"
    vars_path.write_text("Name: Hyperdown", encoding="utf-8")
    assert parse_vars_file(str(vars_path)) == {"Name": "Hyperdown"}
    sidecar_manifest_path = tmp_path / "deck.hd.yaml"
    sidecar_manifest_path.write_text(
        "entry: ./cards.md::Collect\npersistence_policy: sidecar\nretry_limit: 1\n",
        encoding="utf-8",
    )
    sidecar_manifest = load_manifest_or_default(str(sidecar_manifest_path))
    assert sidecar_manifest.entry.startswith("file://")
    assert sidecar_manifest.entry.endswith("cards.md::Collect")
    assert sidecar_manifest.persistence_policy == "sidecar"
    assert sidecar_manifest.retry_limit == 1

    manifest_path = tmp_path / "deck.hd.md"
    manifest_path.write_text(
        """
---
entry: ./cards.md::Collect
persistence_policy: sidecar
retry_limit: 1
---
# Card: Bootstrap
[Start](./cards.md::Collect)
""".strip(),
        encoding="utf-8",
    )
    manifest = load_manifest_or_default(str(manifest_path))
    assert manifest.entry.startswith("file://")
    assert manifest.entry.endswith("cards.md::Collect")
    assert manifest.persistence_policy == "sidecar"
    assert manifest.retry_limit == 1

    cards_path = tmp_path / "cards.md"
    cards_path.write_text("# Card: Main\n[Name](:?Name)", encoding="utf-8")
    default_manifest = load_manifest_or_default(str(cards_path))
    assert default_manifest.entry.endswith("::Main")


def test_parse_vars_file_requires_dict(tmp_path: Path) -> None:
    vars_path = tmp_path / "vars.yaml"
    vars_path.write_text("- not-a-dict", encoding="utf-8")
    with pytest.raises(ValueError):
        parse_vars_file(str(vars_path))


def test_engine_routes_to_error_card_when_input_missing(tmp_path: Path) -> None:
    stack = tmp_path / "stack.md"
    stack.write_text(
        """
# Card: Start
[Need](:?Need)
[on_error](::Err)

# Card: Err
[ErrorOut](:!ErrorOut)
""".strip(),
        encoding="utf-8",
    )
    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=Console(record=True),
        config=EngineConfig(interactive=False, retry_limit=0, error_hop_limit=2),
    )
    state = engine.run(entry=str(stack), vars_override={})
    assert "_error.type" in state.vars


def test_manifest_defaults_remain_when_cli_overrides_not_set(tmp_path: Path) -> None:
    manifest = tmp_path / "deck.hd.md"
    cards = tmp_path / "cards.md"
    cards.write_text("# Card: Main\n[Name](:?Name)", encoding="utf-8")
    manifest.write_text(
        """
---
entry: ./cards.md::Main
retry_limit: 7
error_hop_limit: 9
max_execution_hops: 42
expr_enabled: true
---
# Card: Bootstrap
[Start](./cards.md::Main)
""".strip(),
        encoding="utf-8",
    )
    engine = build_engine(
        adapter=MockACPAdapter(),
        manifest_entry=str(manifest),
        console=Console(record=True),
        interactive=False,
        initial_vars={},
        max_execution_hops=None,
        retry_limit=None,
        error_hop_limit=None,
        expr_enabled=None,
    )
    loaded = load_manifest_or_default(str(manifest))
    assert loaded.retry_limit == 7
    assert loaded.error_hop_limit == 9
    assert loaded.max_execution_hops == 42
    assert loaded.expr_enabled is True
    assert isinstance(engine, HyperdownEngine)


def test_markdown_front_matter_deck_single_file_defaults_entry(tmp_path: Path) -> None:
    deck_file = tmp_path / "single.hd.md"
    deck_file.write_text(
        """
---
persistence_policy: sidecar
retry_limit: 4
---
# Card: Main
[Topic](:?Topic)
""".strip(),
        encoding="utf-8",
    )
    manifest = load_manifest_or_default(str(deck_file))
    assert manifest.entry == f"file://{deck_file.resolve()}::Main"
    assert manifest.persistence_policy == "sidecar"
    assert manifest.retry_limit == 4


def test_markdown_front_matter_deck_multi_file_entry_resolution(tmp_path: Path) -> None:
    deck_file = tmp_path / "deck.hd.md"
    cards_file = tmp_path / "cards.hd.md"
    cards_file.write_text("# Card: Collect\n[Topic](:?Topic)", encoding="utf-8")
    deck_file.write_text(
        """
---
entry: ./cards.hd.md::Collect
on_error: ./cards.hd.md::Collect
retry_limit: 3
---
# Card: Bootstrap
[Go](./cards.hd.md::Collect)
""".strip(),
        encoding="utf-8",
    )
    manifest = load_manifest_or_default(str(deck_file))
    assert manifest.entry == f"file://{cards_file.resolve()}::Collect"
    assert manifest.on_error == f"file://{cards_file.resolve()}::Collect"
    assert manifest.retry_limit == 3


def test_collect_input_values_uses_single_line_prompt_for_default_input(
    monkeypatch,
) -> None:  # type: ignore[no-untyped-def]
    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=Console(record=True),
        config=EngineConfig(interactive=True),
    )
    card = Card(
        name="Main",
        source_uri="file:///tmp/sample.md",
        raw_content="",
        input_cells=[Cell(label="Topic", variable="Topic", kind="input")],
    )
    state = SessionState()

    monkeypatch.setattr("hyperdown.execution.Prompt.ask", lambda *args, **kwargs: "Hyperdown")

    engine._collect_input_values(card, state)
    assert state.vars["Topic"] == "Hyperdown"


def test_collect_input_values_supports_multiline_input_with_line_limit(
    monkeypatch,
) -> None:  # type: ignore[no-untyped-def]
    console = Console(record=True)
    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=console,
        config=EngineConfig(interactive=True),
    )
    card = Card(
        name="Main",
        source_uri="file:///tmp/sample.md",
        raw_content="",
        input_cells=[Cell(label="Features", variable="Features", kind="input", max_lines=3)],
    )
    state = SessionState()

    lines = iter(["feat-1", "feat-2", ""])
    monkeypatch.setattr(console, "input", lambda *args, **kwargs: next(lines))

    engine._collect_input_values(card, state)
    assert state.vars["Features"] == "feat-1\nfeat-2"


def test_manifest_parses_lua_enabled_flag(tmp_path: Path) -> None:
    deck_file = tmp_path / "deck.hd.md"
    deck_file.write_text(
        """
---
lua_enabled: true
---
# Card: Main
[Topic](:?Topic)
""".strip(),
        encoding="utf-8",
    )
    manifest = load_manifest_or_default(str(deck_file))
    assert manifest.lua_enabled is True


def test_engine_dispatches_lua_response_lifecycle_hooks(
    tmp_path: Path,
    monkeypatch,
) -> None:  # type: ignore[no-untyped-def]
    stack = tmp_path / "stack.hd.md"
    stack.write_text(
        """
---
lua_enabled: true
retry_limit: 0
---
# Card: Start
[Topic](:?Topic)
[Next](::Extract)
```lua card:on_response
hd.response_seen = "yes"
```
```lua card:on_after_extract
hd.after_extract_seen = "yes"
```
```prompt
Write about {{Topic}}.
```

# Card: Extract
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)
""".strip(),
        encoding="utf-8",
    )

    class FakeLuaRuntime:
        def __init__(self, state: SessionState) -> None:
            self.state = state
            self.events: list[tuple[str, str]] = []
            self._next: str | None = None

        def dispatch(
            self,
            *,
            card: Card,
            scope: str,
            event: str,
            object_id: str | None = None,
            value: str | None = None,
            response: str | None = None,
        ) -> None:
            del object_id, value
            self.events.append((card.name, event))
            if scope == "card" and event == "on_response" and response is not None:
                self.state.vars["lua_response_seen"] = "yes"
            if scope == "card" and event == "on_after_extract":
                self.state.vars["lua_after_extract_seen"] = "yes"

        def consume_goto_target(self) -> str | None:
            target = self._next
            self._next = None
            return target

    runtime_holder: dict[str, LuaHookRuntime] = {}

    def fake_build_lua_runtime(*, state: SessionState, console: Console) -> LuaHookRuntime:
        del console
        runtime = FakeLuaRuntime(state)
        runtime_holder["runtime"] = runtime
        return runtime

    monkeypatch.setattr("hyperdown.execution.build_lua_runtime", fake_build_lua_runtime)
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=URIResolver(policy=URITrustPolicy()),
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(stack), vars_override={"Topic": "Hyperdown"})
    assert state.vars["Draft"] == "Draft for prompt."
    assert state.vars["lua_response_seen"] == "yes"
    assert state.vars["lua_after_extract_seen"] == "yes"
    fake_runtime = runtime_holder["runtime"]
    assert ("Start", "on_response") in fake_runtime.events
    assert ("Start", "on_after_extract") in fake_runtime.events


def test_engine_renders_card_and_extraction_diagnostics(tmp_path: Path) -> None:
    stack = tmp_path / "stack.md"
    stack.write_text(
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
    console = Console(record=True, width=160)
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=URIResolver(policy=URITrustPolicy()),
        console=console,
        config=EngineConfig(interactive=False),
    )
    engine.run(entry=str(stack), vars_override={"Topic": "Hyperdown"})
    rendered = console.export_text()
    assert "Card: Main" in rendered
    assert "Extraction Results: Main" in rendered


def test_engine_appends_layer1_contract_and_captures_prompt_response(tmp_path: Path) -> None:
    stack = tmp_path / "stack.md"
    stack.write_text(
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

    class CaptureAdapter:
        def __init__(self) -> None:
            self.prompts: list[str] = []

        def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
            del context_vars
            self.prompts.append(prompt)
            return "```Draft\ncaptured\n```"

    adapter = CaptureAdapter()
    engine = HyperdownEngine(
        adapter=adapter,
        resolver=URIResolver(policy=URITrustPolicy()),
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(stack), vars_override={"Topic": "Hyperdown"})

    assert state.vars["Draft"] == "captured"
    assert state.vars["_raw_response"] == "```Draft\ncaptured\n```"
    sent_prompt = adapter.prompts[0]
    assert "Write about Hyperdown." in sent_prompt
    assert "Return the response using exactly these fenced blocks:" in sent_prompt
    assert "```Draft" in sent_prompt
    assert state.vars["_last_prompt"] == sent_prompt


def test_engine_keeps_layer1_value_when_layer2_extracts_same_key(tmp_path: Path) -> None:
    stack = tmp_path / "stack.md"
    stack.write_text(
        """
# Card: Main
[Draft](:!Draft)
```prompt
Generate
```
```extract
{{Draft|regex:Draft marker: ([^\n]+)}}
```
""".strip(),
        encoding="utf-8",
    )

    class LayerConflictAdapter:
        def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
            del prompt, context_vars
            return "```Draft\nfrom-layer1\n```\n\nDraft marker: from-layer2"

    engine = HyperdownEngine(
        adapter=LayerConflictAdapter(),
        resolver=URIResolver(policy=URITrustPolicy()),
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(stack), vars_override={})
    assert state.vars["Draft"] == "from-layer1"
