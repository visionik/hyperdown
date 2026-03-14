import shutil
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from rich.console import Console

from hyperdown.acp import MockACPAdapter
from hyperdown.execution import EngineConfig, HyperdownEngine
from hyperdown.models import URITrustPolicy
from hyperdown.resolver import URIResolver


@pytest.mark.integration
def test_iterative_execution_loop_runs_two_cycles(tmp_path: Path) -> None:
    stack_file = tmp_path / "stack.md"
    stack_file.write_text(
        """
# Card: Collect
[Topic](:?Topic)
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)
[Next](::Clarify)
```prompt
Write about {{Topic}}.
```

# Card: Clarify
[OpenQuestions](:?OpenQuestions)
[FinalSpec](:!FinalSpec)
```prompt
Resolve these questions: {{OpenQuestions}}
```
""".strip(),
        encoding="utf-8",
    )

    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=Console(record=True),
        config=EngineConfig(
            interactive=False,
            initial_vars={"Topic": "Hyperdown"},
            max_execution_hops=10,
        ),
    )
    state = engine.run(entry=str(stack_file), vars_override={"Topic": "Hyperdown"})
    assert "Draft" in state.vars
    assert "OpenQuestions" in state.vars
    assert "FinalSpec" in state.vars


@pytest.mark.integration
def test_extraction_card_consumes_previous_raw_response(tmp_path: Path) -> None:
    stack_file = tmp_path / "stack.md"
    stack_file.write_text(
        """
# Card: PromptOnly
[Topic](:?Topic)
[Next](::ExtractOnly)
```prompt
Write about {{Topic}}.
```

# Card: ExtractOnly
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)
""".strip(),
        encoding="utf-8",
    )

    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=Console(record=True),
        config=EngineConfig(interactive=False, initial_vars={"Topic": "Hyperdown"}),
    )
    state = engine.run(entry=str(stack_file), vars_override={"Topic": "Hyperdown"})
    assert state.vars["Draft"] == "Draft for prompt."
    assert state.vars["OpenQuestions"] == "What constraints remain?"
    assert "```Draft" in state.vars["_raw_response"]
    assert state.vars["_last_prompt"] == "Write about Hyperdown."


@pytest.mark.integration
def test_frontmatter_on_error_override_is_scoped_to_current_file(tmp_path: Path) -> None:
    entry_file = tmp_path / "entry.hd.md"
    cards_a_file = tmp_path / "cards-a.hd.md"
    cards_b_file = tmp_path / "cards-b.hd.md"

    entry_file.write_text(
        """
---
entry: ./cards-a.hd.md::Start
on_error: ::EntryError
retry_limit: 0
---
# Card: EntryError
[Next](::DoneEntry)

# Card: DoneEntry
""".strip(),
        encoding="utf-8",
    )
    cards_a_file.write_text(
        """
# Card: Start
[Go](./cards-b.hd.md::Fail)
""".strip(),
        encoding="utf-8",
    )
    cards_b_file.write_text(
        """
---
on_error: ::BError
retry_limit: 0
---
# Card: Fail
[Need](:?Need)

# Card: BError
[Next](::DoneB)

# Card: DoneB
""".strip(),
        encoding="utf-8",
    )

    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(entry_file), vars_override={})

    assert any(item.endswith("cards-b.hd.md::BError") for item in state.history)
    assert not any(item.endswith("entry.hd.md::EntryError") for item in state.history)


@pytest.mark.integration
def test_sidecar_persistence_resumes_session_across_runs(tmp_path: Path) -> None:
    stack_file = tmp_path / "stack.hd.md"
    stack_file.write_text(
        """
---
persistence_policy: sidecar
---
# Card: Main
[Topic](:?Topic)
[Draft](:!Draft)
```prompt
Write about {{Topic}}.
```
""".strip(),
        encoding="utf-8",
    )

    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    first = engine.run(entry=str(stack_file), vars_override={"Topic": "Hyperdown"})
    assert first.vars["Topic"] == "Hyperdown"
    assert "Draft" in first.vars

    second = engine.run(entry=str(stack_file), vars_override={})
    assert second.vars["Topic"] == "Hyperdown"
    assert "Draft" in second.vars


@pytest.mark.integration
def test_error_card_halt_recovery_action(tmp_path: Path) -> None:
    stack_file = tmp_path / "stack.hd.md"
    stack_file.write_text(
        """
---
retry_limit: 0
on_error: ::Err
---
# Card: Main
```prompt
Generate
```

# Card: Err
[Halt](::@halt)
""".strip(),
        encoding="utf-8",
    )

    class AlwaysFailAdapter:
        def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
            del prompt, context_vars
            raise RuntimeError("transport boom")

    engine = HyperdownEngine(
        adapter=AlwaysFailAdapter(),
        resolver=URIResolver(policy=URITrustPolicy()),
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(stack_file), vars_override={})
    assert state.vars["_error.type"] == "RuntimeError"
    assert state.vars["_error.card"] == "Main"


@pytest.mark.integration
def test_error_card_retry_recovery_action(tmp_path: Path) -> None:
    stack_file = tmp_path / "stack.hd.md"
    stack_file.write_text(
        """
---
retry_limit: 0
on_error: ::Err
---
# Card: Main
[Draft](:!Draft)
```prompt
Generate
```

# Card: Err
[Retry](::@retry)
""".strip(),
        encoding="utf-8",
    )

    class FlakyAdapter:
        def __init__(self) -> None:
            self.calls = 0

        def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
            del prompt, context_vars
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("first attempt fails")
            return "```Draft\nrecovered\n```"

    adapter = FlakyAdapter()
    engine = HyperdownEngine(
        adapter=adapter,
        resolver=URIResolver(policy=URITrustPolicy()),
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(stack_file), vars_override={})
    assert adapter.calls == 2
    assert state.vars["Draft"] == "recovered"


@pytest.mark.integration
def test_error_card_branch_recovery_action(tmp_path: Path) -> None:
    stack_file = tmp_path / "stack.hd.md"
    stack_file.write_text(
        """
---
retry_limit: 0
on_error: ::Err
---
# Card: Main
```prompt
Generate
```

# Card: Err
[Branch](::Fallback)

# Card: Fallback
""".strip(),
        encoding="utf-8",
    )

    class AlwaysFailAdapter:
        def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
            del prompt, context_vars
            raise RuntimeError("transport boom")

    engine = HyperdownEngine(
        adapter=AlwaysFailAdapter(),
        resolver=URIResolver(policy=URITrustPolicy()),
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(stack_file), vars_override={})
    assert state.vars["_error.card"] == "Main"
    assert any(item.endswith("::Err") for item in state.history)


@pytest.mark.integration
def test_error_routing_cycle_detection_with_retry_loop(tmp_path: Path) -> None:
    stack_file = tmp_path / "stack.hd.md"
    stack_file.write_text(
        """
---
retry_limit: 0
error_hop_limit: 20
on_error: ::Err
---
# Card: Main
```prompt
Generate
```

# Card: Err
[Retry](::@retry)
""".strip(),
        encoding="utf-8",
    )

    class AlwaysFailAdapter:
        def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
            del prompt, context_vars
            raise RuntimeError("transport boom")

    engine = HyperdownEngine(
        adapter=AlwaysFailAdapter(),
        resolver=URIResolver(policy=URITrustPolicy()),
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    with pytest.raises(RuntimeError, match="Cycle detected on transition"):
        engine.run(entry=str(stack_file), vars_override={})


@contextmanager
def _serve_directory(directory: Path):
    handler = lambda *args, **kwargs: SimpleHTTPRequestHandler(  # noqa: E731
        *args,
        directory=str(directory),
        **kwargs,
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.integration
def test_fixture_local_multifile_prompt_extract_flow() -> None:
    fixture_dir = Path(__file__).resolve().parents[1] / "fixtures" / "local-multifile"
    deck = fixture_dir / "deck.hd.md"
    resolver = URIResolver(policy=URITrustPolicy())
    engine = HyperdownEngine(
        adapter=MockACPAdapter(),
        resolver=resolver,
        console=Console(record=True),
        config=EngineConfig(interactive=False),
    )
    state = engine.run(entry=str(deck), vars_override={"Topic": "Hyperdown"})
    assert state.vars["Draft"] == "Draft for prompt."
    assert state.vars["OpenQuestions"] == "What constraints remain?"


@pytest.mark.integration
def test_fixture_remote_uri_stack_prompt_extract_flow(tmp_path: Path) -> None:
    fixture_dir = Path(__file__).resolve().parents[1] / "fixtures" / "remote"
    working_remote = tmp_path / "remote"
    working_remote.mkdir(parents=True)
    shutil.copy2(fixture_dir / "remote-stack.hd.md", working_remote / "remote-stack.hd.md")

    with _serve_directory(working_remote) as base_url:
        manifest = tmp_path / "remote-manifest.hd.yaml"
        manifest.write_text(
            (
                f"entry: {base_url}/remote-stack.hd.md::Main\n"
                "retry_limit: 0\n"
                "on_error: ::Err\n"
                "uri_policy:\n"
                "  allow_http: true\n"
                "  allowed_domains: [127.0.0.1]\n"
                "  request_timeout_seconds: 5\n"
                "  max_response_bytes: 1000000\n"
                "  max_fetch_retries: 1\n"
            ),
            encoding="utf-8",
        )
        resolver = URIResolver(policy=URITrustPolicy(allow_http=True))
        engine = HyperdownEngine(
            adapter=MockACPAdapter(),
            resolver=resolver,
            console=Console(record=True),
            config=EngineConfig(interactive=False),
        )
        state = engine.run(entry=str(manifest), vars_override={"Topic": "Remote run"})
        assert state.vars["Draft"] == "Draft for prompt."
        assert state.vars["OpenQuestions"] == "What constraints remain?"
