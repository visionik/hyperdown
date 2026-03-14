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
