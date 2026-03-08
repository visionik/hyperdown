from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Protocol

import requests


class ACPAdapter(Protocol):
    def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
        ...


@dataclass(slots=True)
class MockACPAdapter:
    def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
        if "Resolve these questions:" in prompt:
            questions = context_vars.get("OpenQuestions", "None")
            return f"```FinalSpec\nResolved spec from: {questions}\n```"
        return (
            "```Draft\nDraft for prompt.\n```\n\n"
            "```OpenQuestions\nWhat constraints remain?\n```"
        )


@dataclass(slots=True)
class HttpACPAdapter:
    endpoint: str
    timeout_seconds: int = 30
    api_key: str | None = None

    def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {"prompt": prompt, "vars": context_vars}
        response = requests.post(
            self.endpoint,
            headers=headers,
            json=payload,
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        for key in ("response", "text", "content"):
            value = data.get(key)
            if isinstance(value, str):
                return value
        raise RuntimeError("ACP HTTP response missing expected text field")


class _SdkClientCollector:
    def __init__(self) -> None:
        self._chunks: list[str] = []

    async def request_permission(
        self,
        options: Any,  # noqa: ARG002
        session_id: str,  # noqa: ARG002
        tool_call: Any,  # noqa: ARG002
        **kwargs: Any,  # noqa: ARG002
    ) -> dict[str, object]:
        return {"outcome": {"outcome": "cancelled"}}

    async def session_update(
        self,
        session_id: str,  # noqa: ARG002
        update: Any,
        **kwargs: Any,  # noqa: ARG002
    ) -> None:
        content = getattr(update, "content", None)
        text: str | None = None
        if isinstance(content, dict):
            candidate = content.get("text")
            if isinstance(candidate, str):
                text = candidate
        else:
            candidate = getattr(content, "text", None)
            if isinstance(candidate, str):
                text = candidate
        if text:
            self._chunks.append(text)

    async def ext_method(
        self,
        method: str,  # noqa: ARG002
        params: dict[str, Any],  # noqa: ARG002
    ) -> dict[str, Any]:
        return {}

    async def ext_notification(
        self,
        method: str,  # noqa: ARG002
        params: dict[str, Any],  # noqa: ARG002
    ) -> None:
        return None

    def rendered(self) -> str:
        return "\n".join(self._chunks).strip()


class PythonSdkACPAdapter:
    def __init__(self, *, agent_command: str, agent_args: list[str] | None = None) -> None:
        try:
            import acp  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("ACP Python SDK not installed in current environment") from exc
        self._sdk = acp
        self._agent_command = agent_command
        self._agent_args = agent_args or []

    def send_prompt(self, prompt: str, context_vars: dict[str, str]) -> str:
        return asyncio.run(self._send_prompt_async(prompt, context_vars))

    async def _send_prompt_async(self, prompt: str, context_vars: dict[str, str]) -> str:
        del context_vars
        client = _SdkClientCollector()
        async with self._sdk.spawn_agent_process(
            client,
            self._agent_command,
            *self._agent_args,
            env=os.environ.copy(),
        ) as (conn, _process):
            protocol_version = getattr(self._sdk, "PROTOCOL_VERSION", 1)
            await conn.initialize(protocol_version=protocol_version, client_capabilities=None)
            session = await conn.new_session(cwd=os.getcwd(), mcp_servers=[])
            await conn.prompt(
                session_id=session.session_id,
                prompt=[self._sdk.text_block(prompt)],
            )
        return client.rendered()


def build_acp_adapter(
    *,
    use_mock: bool,
    prefer_sdk: bool,
    http_endpoint: str | None,
    sdk_agent_command: str | None = None,
    sdk_agent_args: list[str] | None = None,
) -> ACPAdapter:
    if use_mock:
        return MockACPAdapter()
    if prefer_sdk:
        try:
            if not sdk_agent_command:
                raise RuntimeError("ACP SDK selected but --acp-agent-command was not provided")
            return PythonSdkACPAdapter(
                agent_command=sdk_agent_command,
                agent_args=sdk_agent_args,
            )
        except RuntimeError:
            if http_endpoint:
                return HttpACPAdapter(endpoint=http_endpoint)
            raise
    if http_endpoint:
        return HttpACPAdapter(endpoint=http_endpoint)
    raise RuntimeError("No ACP adapter available (set --acp-mock or --acp-endpoint)")
