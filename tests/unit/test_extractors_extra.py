from __future__ import annotations

import pytest

from hyperdown.extractors import ExtractionError, extract_with_template


def test_jsonpath_extraction_from_json_response() -> None:
    response = '{"analysis":{"confidence":"HIGH"}}'
    template = "{{Confidence|jsonpath:analysis.confidence}}"
    out = extract_with_template(response, template)
    assert out["Confidence"] == "HIGH"


def test_expr_extraction_enabled() -> None:
    response = "abcdef"
    template = "{{Part|expr:response[1:4]}}"
    out = extract_with_template(response, template, allow_expr=True)
    assert out["Part"] == "bcd"


def test_expr_extraction_rejects_unsafe_ast() -> None:
    response = "abc"
    template = "{{Part|expr:__import__('os').system('echo bad')}}"
    with pytest.raises(ExtractionError):
        extract_with_template(response, template, allow_expr=True)


def test_expr_extraction_rejects_overlong_expression() -> None:
    response = "abc"
    expr = "a" * 600
    template = f"{{{{Part|expr:{expr}}}}}"
    with pytest.raises(ExtractionError):
        extract_with_template(response, template, allow_expr=True)


def test_expr_extraction_rejects_oversized_response() -> None:
    response = "x" * 250_000
    template = "{{Part|expr:response[0:3]}}"
    with pytest.raises(ExtractionError):
        extract_with_template(response, template, allow_expr=True)
