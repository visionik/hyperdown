from __future__ import annotations

import builtins

import pytest

import hyperdown.extractors as extractors
from hyperdown.extractors import (
    ExtractionError,
    extract_layer1_fenced_blocks,
    extract_with_template,
)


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


def test_layer1_duplicate_fence_names_are_deterministic() -> None:
    response = "```A\none\n```\n\n```A\ntwo\n```"
    extracted = extract_layer1_fenced_blocks(response)
    assert extracted["A"] == "two"


def test_extract_template_rejects_malformed_strategy_token() -> None:
    response = "value"
    template = "{{Bad|regex}}"
    with pytest.raises(ExtractionError):
        extract_with_template(response, template)


def test_extract_template_rejects_invalid_variable_token() -> None:
    with pytest.raises(ExtractionError):
        extract_with_template("x", "{{1Invalid}}")


def test_extract_template_rejects_unsupported_strategy() -> None:
    with pytest.raises(ExtractionError):
        extract_with_template("x", "{{A|unknown:value}}")


def test_mixed_template_ignores_plain_placeholders_when_strategy_present() -> None:
    response = "match=ok plain=ignored"
    template = "{{A|regex:match=(\\w+)}} {{Plain}}"
    out = extract_with_template(response, template)
    assert out == {"A": "ok"}


def test_anchor_pattern_returns_empty_dict_when_not_matching() -> None:
    response = "Root cause: bad config"
    template = "Confidence: {{Confidence}}"
    out = extract_with_template(response, template)
    assert out == {}


def test_regex_strategy_raises_when_no_match() -> None:
    with pytest.raises(ExtractionError):
        extract_with_template("x", "{{A|regex:nope(\\d+)}}")


def test_regex_strategy_returns_full_match_without_capture_group() -> None:
    out = extract_with_template("abc-123", "{{A|regex:[a-z]+-\\d+}}")
    assert out["A"] == "abc-123"


def test_jsonpath_strategy_requires_json_response() -> None:
    with pytest.raises(ExtractionError):
        extract_with_template("not json", "{{A|jsonpath:a.b}}")


def test_jsonpath_strategy_raises_when_path_missing() -> None:
    with pytest.raises(ExtractionError):
        extract_with_template('{"a":{"b":"x"}}', "{{A|jsonpath:a.c}}")


def test_jsonpath_strategy_serializes_non_string_values() -> None:
    out = extract_with_template('{"a":{"b":[1,2]}}', "{{A|jsonpath:a.b}}")
    assert out["A"] == "[1, 2]"


def test_expr_extraction_enforces_wall_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("hyperdown.extractors.MAX_EXPR_WALL_TIME_SECONDS", 0.0)
    response = "abc"
    template = "{{Part|expr:response}}"
    with pytest.raises(ExtractionError, match="wall time"):
        extract_with_template(response, template, allow_expr=True)


def test_expr_extraction_enforces_result_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("hyperdown.extractors.MAX_EXPR_RESULT_CHARS", 16)
    response = "x"
    template = "{{Part|expr:response * 32}}"
    with pytest.raises(ExtractionError, match="max allowed size"):
        extract_with_template(response, template, allow_expr=True)


class _QueueRecorder:
    def __init__(self) -> None:
        self.items: list[tuple[str, str]] = []

    def put(self, item: tuple[str, str]) -> None:
        self.items.append(item)


def test_expr_worker_success_path(monkeypatch: pytest.MonkeyPatch) -> None:
    queue = _QueueRecorder()
    monkeypatch.setattr(extractors, "_set_soft_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(extractors, "_try_set_memory_limit", lambda *args, **kwargs: None)
    extractors._expr_worker(queue, "abc", "response[0:1]", 1024, 1, 8)
    assert queue.items[-1] == ("ok", "a")


def test_expr_worker_result_size_error(monkeypatch: pytest.MonkeyPatch) -> None:
    queue = _QueueRecorder()
    monkeypatch.setattr(extractors, "_set_soft_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(extractors, "_try_set_memory_limit", lambda *args, **kwargs: None)
    extractors._expr_worker(queue, "abc", "response * 10", 1024, 1, 2)
    status, message = queue.items[-1]
    assert status == "err"
    assert "max allowed size" in message


def test_expr_worker_limit_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    queue = _QueueRecorder()

    def _fail_limit(*args: object, **kwargs: object) -> None:
        raise ValueError("bad limit")

    monkeypatch.setattr(extractors, "_set_soft_limit", _fail_limit)
    extractors._expr_worker(queue, "abc", "response", 1024, 1, 10)
    status, message = queue.items[-1]
    assert status == "err"
    assert "failed to apply expr sandbox limits" in message


def test_expr_worker_import_error(monkeypatch: pytest.MonkeyPatch) -> None:
    queue = _QueueRecorder()
    real_import = builtins.__import__

    def _fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "resource":
            raise ImportError("no resource")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    extractors._expr_worker(queue, "abc", "response", 1024, 1, 10)
    status, message = queue.items[-1]
    assert status == "err"
    assert "unsupported on this platform" in message


def test_set_soft_limit_handles_infinite_and_finite_hard_limits() -> None:
    calls: list[tuple[int, tuple[int, int]]] = []

    class FakeResource:
        RLIM_INFINITY = 999

        @staticmethod
        def getrlimit(limit_name: int) -> tuple[int, int]:
            if limit_name == 1:
                return (5, 999)
            return (5, 7)

        @staticmethod
        def setrlimit(limit_name: int, values: tuple[int, int]) -> None:
            calls.append((limit_name, values))

    extractors._set_soft_limit(FakeResource(), 1, 10)
    extractors._set_soft_limit(FakeResource(), 2, 10)
    assert calls[0] == (1, (10, 999))
    assert calls[1] == (2, (7, 7))


def test_try_set_memory_limit_falls_through_until_success(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    class FakeResource:
        RLIMIT_AS = 1
        RLIMIT_DATA = 2

    def _fake_set_soft_limit(resource_module: object, limit_name: int, requested: int) -> None:
        del resource_module, requested
        calls.append(limit_name)
        if limit_name == 1:
            raise ValueError("nope")

    monkeypatch.setattr(extractors, "_set_soft_limit", _fake_set_soft_limit)
    extractors._try_set_memory_limit(FakeResource(), 128)
    assert calls == [1, 2]
