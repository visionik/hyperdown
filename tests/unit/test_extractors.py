import pytest

from hyperdown.extractors import (
    ExtractionError,
    extract_layer1_fenced_blocks,
    extract_with_template,
)


def test_layer1_fenced_extraction() -> None:
    response = "```A\none\n```\n\n```B\ntwo\n```"
    out = extract_layer1_fenced_blocks(response)
    assert out["A"] == "one"
    assert out["B"] == "two"


def test_anchor_template_extraction() -> None:
    response = "Root cause: bad config\nConfidence: HIGH"
    template = "Root cause: {{RootCause}}\nConfidence: {{Confidence}}"
    out = extract_with_template(response, template)
    assert out["RootCause"] == "bad config"
    assert out["Confidence"] == "HIGH"


def test_regex_strategy_extraction() -> None:
    response = "Result => value-123"
    template = "{{Result|regex:Result => ([a-z0-9-]+)}}"
    out = extract_with_template(response, template)
    assert out["Result"] == "value-123"


def test_expr_strategy_requires_explicit_enablement() -> None:
    response = "abcdef"
    template = "{{Part|expr:response[0:3]}}"
    with pytest.raises(ExtractionError):
        extract_with_template(response, template, allow_expr=False)
