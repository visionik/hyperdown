from __future__ import annotations

import pytest

from hyperdown.prompting import append_layer1_contract, render_prompt


def test_render_prompt_interpolates_and_validates_required_variables() -> None:
    rendered = render_prompt("Hello {{Name}}", {"Name": "Hyperdown"})
    assert rendered == "Hello Hyperdown"
    with pytest.raises(KeyError):
        render_prompt("Hello {{Missing}}", {})


def test_append_layer1_contract_adds_unique_fenced_block_instructions() -> None:
    prompt = append_layer1_contract("Write summary.", ["Draft", "Draft", "FinalSpec"])
    assert "Write summary." in prompt
    assert prompt.count("```Draft") == 1
    assert "```FinalSpec" in prompt
