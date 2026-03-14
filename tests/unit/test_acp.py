from __future__ import annotations

import asyncio
import builtins
import sys
from types import ModuleType, SimpleNamespace

import pytest
import requests

from hyperdown.acp import (
    ACPTransportError,
    HttpACPAdapter,
    MockACPAdapter,
    PythonSdkACPAdapter,
    _SdkClientCollector,
    build_acp_adapter,
)


class _DummyResponse:
    def __init__(
        self,
        payload: object,
        *,
        headers: dict[str, str] | None = None,
        text: str = "",
        raise_error: Exception | None = None,
    ) -> None:
        self._payload = payload
        self.headers = headers or {"Content-Type": "application/json"}
        self.text = text
        self._raise_error = raise_error

    def raise_for_status(self) -> None:
        if self._raise_error is not None:
            raise self._raise_error
        return None

    def json(self) -> object:
        return self._payload


def test_mock_adapter_returns_structured_fenced_blocks() -> None:
    adapter = MockACPAdapter()
    output = adapter.send_prompt("Write about X", {})
    assert "```Draft" in output
    assert "```OpenQuestions" in output


def test_mock_adapter_resolve_questions_branch() -> None:
    adapter = MockACPAdapter()
    output = adapter.send_prompt("Resolve these questions:", {"OpenQuestions": "Q1"})
    assert "```FinalSpec" in output
    assert "Q1" in output


def test_http_adapter_reads_content_field(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_post(*args: object, **kwargs: object) -> _DummyResponse:
        return _DummyResponse({"content": "ok"})

    monkeypatch.setattr("hyperdown.acp.requests.post", _fake_post)
    adapter = HttpACPAdapter(endpoint="https://example.test/acp")
    out = adapter.send_prompt("prompt", {"x": "1"})
    assert out == "ok"


def test_http_adapter_uses_auth_header_and_response_field(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def _fake_post(*args: object, **kwargs: object) -> _DummyResponse:
        captured["headers"] = kwargs.get("headers")
        return _DummyResponse({"response": "ok2"})

    monkeypatch.setattr("hyperdown.acp.requests.post", _fake_post)
    adapter = HttpACPAdapter(endpoint="https://example.test/acp", api_key="token")
    out = adapter.send_prompt("prompt", {})
    assert out == "ok2"
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert headers["Authorization"] == "Bearer token"


def test_http_adapter_raises_when_response_missing_text_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fake_post(*args: object, **kwargs: object) -> _DummyResponse:
        return _DummyResponse({"unused": "value"})

    monkeypatch.setattr("hyperdown.acp.requests.post", _fake_post)
    adapter = HttpACPAdapter(endpoint="https://example.test/acp")
    with pytest.raises(ACPTransportError, match="protocol:"):
        adapter.send_prompt("prompt", {})


def test_http_adapter_retries_timeout_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    def _fake_post(*args: object, **kwargs: object) -> _DummyResponse:
        calls["count"] += 1
        if calls["count"] < 3:
            raise requests.Timeout("slow")
        return _DummyResponse({"text": "ok"})

    monkeypatch.setattr("hyperdown.acp.requests.post", _fake_post)
    adapter = HttpACPAdapter(endpoint="https://example.test/acp", max_retries=2)
    out = adapter.send_prompt("prompt", {})
    assert out == "ok"
    assert calls["count"] == 3


def test_http_adapter_maps_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    http_error = requests.HTTPError("bad gateway")
    http_error.response = SimpleNamespace(status_code=502)  # type: ignore[assignment]

    def _fake_post(*args: object, **kwargs: object) -> _DummyResponse:
        return _DummyResponse({"unused": "value"}, raise_error=http_error)

    monkeypatch.setattr("hyperdown.acp.requests.post", _fake_post)
    adapter = HttpACPAdapter(endpoint="https://example.test/acp")
    with pytest.raises(ACPTransportError, match="http:"):
        adapter.send_prompt("prompt", {})


def test_http_adapter_maps_network_error_after_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    def _fake_post(*args: object, **kwargs: object) -> _DummyResponse:
        calls["count"] += 1
        raise requests.ConnectionError("network down")

    monkeypatch.setattr("hyperdown.acp.requests.post", _fake_post)
    adapter = HttpACPAdapter(endpoint="https://example.test/acp", max_retries=1)
    with pytest.raises(ACPTransportError, match="network:"):
        adapter.send_prompt("prompt", {})
    assert calls["count"] == 2


def test_http_adapter_parses_sse_fallback_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_post(*args: object, **kwargs: object) -> _DummyResponse:
        return _DummyResponse(
            {},
            headers={"Content-Type": "text/event-stream"},
            text='data: {"text":"first"}\n\ndata: second\n\ndata: [DONE]\n',
        )

    monkeypatch.setattr("hyperdown.acp.requests.post", _fake_post)
    adapter = HttpACPAdapter(endpoint="https://example.test/acp")
    out = adapter.send_prompt("prompt", {})
    assert out == "first\nsecond"


def test_build_adapter_http_when_sdk_disabled() -> None:
    adapter = build_acp_adapter(
        use_mock=False,
        prefer_sdk=False,
        http_endpoint="https://example.test/acp",
    )
    assert isinstance(adapter, HttpACPAdapter)


def test_build_adapter_requires_transport() -> None:
    with pytest.raises(RuntimeError):
        build_acp_adapter(use_mock=False, prefer_sdk=False, http_endpoint=None)


def test_build_adapter_sdk_missing_raises_without_http_fallback() -> None:
    with pytest.raises(RuntimeError):
        build_acp_adapter(use_mock=False, prefer_sdk=True, http_endpoint=None)


def test_build_adapter_without_sdk_command_falls_back_to_http() -> None:
    adapter = build_acp_adapter(
        use_mock=False,
        prefer_sdk=True,
        http_endpoint="https://example.test/acp",
        sdk_agent_command=None,
    )
    assert isinstance(adapter, HttpACPAdapter)


def test_build_adapter_without_sdk_command_and_no_http_raises() -> None:
    with pytest.raises(RuntimeError):
        build_acp_adapter(
            use_mock=False,
            prefer_sdk=True,
            http_endpoint=None,
            sdk_agent_command=None,
        )


def test_sdk_collector_captures_text_chunk() -> None:
    class _Chunk:
        class _Content:
            text = "hello"

        content = _Content()

    collector = _SdkClientCollector()
    asyncio.run(collector.session_update("session", _Chunk()))
    assert collector.rendered() == "hello"


def test_sdk_collector_supports_dict_content_and_ext_methods() -> None:
    class _Chunk:
        content = {"text": "world"}

    collector = _SdkClientCollector()
    asyncio.run(collector.session_update("session", _Chunk()))
    permission = asyncio.run(collector.request_permission({}, "s", {}))
    ext = asyncio.run(collector.ext_method("x", {}))
    note = asyncio.run(collector.ext_notification("x", {}))
    assert collector.rendered() == "world"
    assert permission == {"outcome": {"outcome": "cancelled"}}
    assert ext == {}
    assert note is None


def test_sdk_adapter_runs_against_fake_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_module = _build_fake_acp_module()
    monkeypatch.setitem(sys.modules, "acp", fake_module)
    adapter = PythonSdkACPAdapter(agent_command="python", agent_args=["agent.py"])
    out = adapter.send_prompt("hello", {})
    assert out == "from sdk"


def test_build_adapter_prefers_sdk_when_command_provided(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = _build_fake_acp_module()
    monkeypatch.setitem(sys.modules, "acp", fake_module)
    adapter = build_acp_adapter(
        use_mock=False,
        prefer_sdk=True,
        http_endpoint=None,
        sdk_agent_command="python",
        sdk_agent_args=["agent.py"],
    )
    assert isinstance(adapter, PythonSdkACPAdapter)


def test_sdk_adapter_init_raises_runtime_when_sdk_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import = builtins.__import__

    def _fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "acp":
            raise ImportError("missing")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    with pytest.raises(RuntimeError):
        PythonSdkACPAdapter(agent_command="python")


def _build_fake_acp_module() -> ModuleType:
    module = ModuleType("acp")
    module.PROTOCOL_VERSION = 1

    def text_block(text: str) -> dict[str, str]:
        return {"type": "text", "text": text}

    module.text_block = text_block

    class _Conn:
        async def initialize(self, protocol_version: int, client_capabilities: object) -> None:  # noqa: ARG002
            return None

        async def new_session(self, cwd: str, mcp_servers: list[object]) -> object:  # noqa: ARG002
            return SimpleNamespace(session_id="session-1")

        async def prompt(self, session_id: str, prompt: list[object]) -> None:  # noqa: ARG002
            update = SimpleNamespace(content=SimpleNamespace(text="from sdk"))
            await self._client.session_update("session-1", update)

    class _ProcessCtx:
        def __init__(self, client: object) -> None:
            self._client = client
            self._conn = _Conn()
            self._conn._client = client  # type: ignore[attr-defined]

        async def __aenter__(self) -> tuple[object, object]:
            return (self._conn, object())

        async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:  # noqa: ARG002
            return None

    def spawn_agent_process(
        client: object,
        command: str,
        *args: object,
        env: dict[str, str],  # noqa: ARG001
    ) -> object:
        return _ProcessCtx(client)

    module.spawn_agent_process = spawn_agent_process
    return module
