from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from hyperdown.acp import ACPAdapter
from hyperdown.extractors import (
    ExtractionError,
    extract_layer1_fenced_blocks,
    extract_with_template,
)
from hyperdown.lua_runtime import LuaHookRuntime, build_lua_runtime
from hyperdown.models import Card, CardRef, DeckManifest, ErrorContext, SessionState, URITrustPolicy
from hyperdown.prompting import append_layer1_contract, render_prompt
from hyperdown.resolver import URIResolver
from hyperdown.session import SessionStore

FRONT_MATTER_RE = re.compile(r"\A---\s*\n([\s\S]*?)\n---\s*(?:\n|$)")
DECK_CONFIG_KEYS = {
    "entry",
    "cards",
    "persistence_policy",
    "on_error",
    "retry_limit",
    "error_hop_limit",
    "max_execution_hops",
    "expr_enabled",
    "lua_enabled",
    "uri_policy",
}


@dataclass(slots=True)
class EngineConfig:
    interactive: bool = True
    initial_vars: dict[str, str] = field(default_factory=dict)
    max_execution_hops: int | None = None
    retry_limit: int | None = None
    error_hop_limit: int | None = None
    expr_enabled: bool | None = None


class HyperdownEngine:
    def __init__(
        self,
        *,
        adapter: ACPAdapter,
        resolver: URIResolver,
        console: Console,
        config: EngineConfig,
    ) -> None:
        self._adapter = adapter
        self._resolver = resolver
        self._console = console
        self._config = config

    def run(self, entry: str, vars_override: dict[str, str]) -> SessionState:
        manifest = load_manifest_or_default(entry)
        if self._config.retry_limit is not None:
            manifest.retry_limit = self._config.retry_limit
        if self._config.error_hop_limit is not None:
            manifest.error_hop_limit = self._config.error_hop_limit
        if self._config.max_execution_hops is not None:
            manifest.max_execution_hops = self._config.max_execution_hops
        if self._config.expr_enabled is not None:
            manifest.expr_enabled = self._config.expr_enabled

        entry_ref = self._resolver.resolve_target("", manifest.entry)
        session_store = SessionStore(
            persistence_policy=manifest.persistence_policy,
            entry_uri=entry_ref.uri,
        )
        state = session_store.load()
        state.vars.update(self._config.initial_vars)
        state.vars.update(vars_override)

        current_ref = entry_ref
        retries_per_card: dict[str, int] = {}
        transition_count: dict[tuple[str, str], int] = {}
        pending_retry_ref: CardRef | None = None
        error_hops = 0
        hops = 0
        lua_runtime: LuaHookRuntime | None = None
        while True:
            active_card: Card | None = None
            active_settings = manifest
            try:
                active_card = self._resolver.load_card(current_ref, base_uri=current_ref.uri)
                active_settings = _apply_file_overrides(
                    manifest,
                    active_card.source_uri,
                    self._resolver,
                )
                self._resolver.set_policy(active_settings.uri_policy)
                if active_settings.lua_enabled and active_card.lua_hooks and lua_runtime is None:
                    lua_runtime = build_lua_runtime(state=state, console=self._console)
                if hops >= active_settings.max_execution_hops:
                    break
                self._render_card(active_card)
                self._dispatch_lua(
                    runtime=lua_runtime if active_settings.lua_enabled else None,
                    card=active_card,
                    scope="card",
                    event="on_open",
                )
                lua_target = self._consume_lua_goto(
                    runtime=lua_runtime if active_settings.lua_enabled else None,
                )
                if lua_target is not None:
                    current_ref = self._transition_to_target(
                        current_ref=current_ref,
                        source_uri=active_card.source_uri,
                        target=lua_target,
                        transition_count=transition_count,
                        state=state,
                    )
                    hops += 1
                    continue
                self._collect_input_values(
                    active_card,
                    state,
                    lua_runtime=lua_runtime if active_settings.lua_enabled else None,
                )
                lua_target = self._consume_lua_goto(
                    runtime=lua_runtime if active_settings.lua_enabled else None,
                )
                if lua_target is not None:
                    current_ref = self._transition_to_target(
                        current_ref=current_ref,
                        source_uri=active_card.source_uri,
                        target=lua_target,
                        transition_count=transition_count,
                        state=state,
                    )
                    hops += 1
                    continue

                if active_card.prompt_template:
                    rendered_prompt = render_prompt(active_card.prompt_template, state.vars)
                    prompt_text = append_layer1_contract(
                        rendered_prompt,
                        [cell.variable for cell in active_card.output_cells],
                    )
                    response = self._adapter.send_prompt(prompt_text, state.vars)
                    state.vars["_raw_response"] = response
                    state.vars["_last_prompt"] = prompt_text
                    self._dispatch_lua(
                        runtime=lua_runtime if active_settings.lua_enabled else None,
                        card=active_card,
                        scope="card",
                        event="on_response",
                        response=response,
                    )
                    extracted = self._apply_extraction(
                        active_card,
                        response,
                        state,
                        active_settings.expr_enabled,
                    )
                    self._render_extraction_results(active_card, extracted)
                    self._dispatch_lua(
                        runtime=lua_runtime if active_settings.lua_enabled else None,
                        card=active_card,
                        scope="card",
                        event="on_after_extract",
                        response=response,
                    )
                elif active_card.extract_template or active_card.output_cells:
                    raw_response = state.vars.get("_raw_response")
                    if raw_response is None and active_card.extract_template:
                        raise ValueError(
                            "Extraction card encountered without available _raw_response"
                        )
                    if raw_response is not None:
                        self._dispatch_lua(
                            runtime=lua_runtime if active_settings.lua_enabled else None,
                            card=active_card,
                            scope="card",
                            event="on_response",
                            response=raw_response,
                        )
                        extracted = self._apply_extraction(
                            active_card,
                            raw_response,
                            state,
                            active_settings.expr_enabled,
                        )
                        self._render_extraction_results(active_card, extracted)
                        self._dispatch_lua(
                            runtime=lua_runtime if active_settings.lua_enabled else None,
                            card=active_card,
                            scope="card",
                            event="on_after_extract",
                            response=raw_response,
                        )

                lua_target = self._consume_lua_goto(
                    runtime=lua_runtime if active_settings.lua_enabled else None,
                )
                if lua_target is not None:
                    current_ref = self._transition_to_target(
                        current_ref=current_ref,
                        source_uri=active_card.source_uri,
                        target=lua_target,
                        transition_count=transition_count,
                        state=state,
                    )
                    hops += 1
                    continue

                next_target = self._select_next_target(active_card)
                if next_target is None:
                    break
                if pending_retry_ref is not None and self._is_recovery_halt_target(next_target):
                    break
                if pending_retry_ref is not None and self._is_recovery_retry_target(next_target):
                    retries_per_card[pending_retry_ref.key()] = 0
                    current_ref = self._transition_to_ref(
                        current_ref=current_ref,
                        next_ref=pending_retry_ref,
                        transition_count=transition_count,
                        state=state,
                    )
                    pending_retry_ref = None
                    hops += 1
                    continue

                current_ref = self._transition_to_target(
                    current_ref=current_ref,
                    source_uri=active_card.source_uri,
                    target=next_target,
                    transition_count=transition_count,
                    state=state,
                )
                pending_retry_ref = None
                hops += 1
            except Exception as exc:  # noqa: BLE001
                card_key = current_ref.key()
                retries = retries_per_card.get(card_key, 0)
                if retries < active_settings.retry_limit:
                    retries_per_card[card_key] = retries + 1
                    continue

                error_hops += 1
                if error_hops > active_settings.error_hop_limit:
                    raise RuntimeError(
                        "Exceeded error_hop_limit while routing error cards"
                    ) from exc

                source_uri = active_card.source_uri if active_card else current_ref.uri
                card_name = active_card.name if active_card else current_ref.card_name
                error_context = ErrorContext(
                    error_type=type(exc).__name__,
                    message=str(exc),
                    card=card_name,
                    source_uri=source_uri,
                )
                state.errors.append(error_context.as_vars())
                state.vars.update(error_context.as_vars())

                on_error_target = active_card.on_error_target if active_card else None
                target = on_error_target or active_settings.on_error
                if not target:
                    self._render_error(error_context=error_context, next_target=None)
                    raise
                self._render_error(error_context=error_context, next_target=target)
                current_ref = self._transition_to_target(
                    current_ref=current_ref,
                    source_uri=source_uri,
                    target=target,
                    transition_count=transition_count,
                    state=state,
                )
                pending_retry_ref = CardRef(
                    uri=source_uri,
                    card_name=card_name,
                )
                hops += 1

        session_store.save(state)
        return state

    def _collect_input_values(
        self,
        card: Card,
        state: SessionState,
        *,
        lua_runtime: LuaHookRuntime | None = None,
    ) -> None:
        for cell in card.input_cells:
            if cell.variable in state.vars:
                continue
            if not self._config.interactive:
                raise ValueError(
                    f"Missing required input variable in non-interactive mode: {cell.variable}"
                )
            if cell.max_lines <= 1:
                value = Prompt.ask(f"{cell.label} ({cell.variable})", console=self._console)
            else:
                value = self._collect_multiline_input(cell.label, cell.variable, cell.max_lines)
            state.vars[cell.variable] = value
            self._dispatch_lua(
                runtime=lua_runtime,
                card=card,
                scope="object",
                event="on_change",
                object_id=cell.label,
                value=value,
            )

    def _collect_multiline_input(self, label: str, variable: str, max_lines: int) -> str:
        self._console.print(
            f"{label} ({variable}) - enter up to {max_lines} lines. "
            "Press Enter on an empty line to finish."
        )
        lines: list[str] = []
        for index in range(max_lines):
            line = self._console.input(f"{variable} [{index + 1}/{max_lines}]> ")
            if line == "":
                break
            lines.append(line)
        return "\n".join(lines)

    def _apply_extraction(
        self,
        card: Card,
        response: str,
        state: SessionState,
        expr_enabled: bool,
    ) -> dict[str, str]:
        extracted = extract_layer1_fenced_blocks(response)
        if card.extract_template:
            try:
                template_extracted = extract_with_template(
                    response,
                    card.extract_template,
                    allow_expr=expr_enabled,
                )
                for key, value in template_extracted.items():
                    if key not in extracted:
                        extracted[key] = value
            except ExtractionError:
                # Keep Layer 1 data if Layer 2 fails.
                pass
        extracted_outputs: dict[str, str] = {}
        for output_cell in card.output_cells:
            if output_cell.variable in extracted:
                state.vars[output_cell.variable] = extracted[output_cell.variable]
                extracted_outputs[output_cell.variable] = extracted[output_cell.variable]
        return extracted_outputs

    @staticmethod
    def _select_next_target(card: Card) -> str | None:
        if not card.navigation_links:
            return None
        return card.navigation_links[0].target

    def _dispatch_lua(
        self,
        *,
        runtime: LuaHookRuntime | None,
        card: Card,
        scope: str,
        event: str,
        object_id: str | None = None,
        value: str | None = None,
        response: str | None = None,
    ) -> None:
        if runtime is None:
            return
        runtime.dispatch(
            card=card,
            scope=scope,
            event=event,
            object_id=object_id,
            value=value,
            response=response,
        )

    @staticmethod
    def _consume_lua_goto(*, runtime: LuaHookRuntime | None) -> str | None:
        if runtime is None:
            return None
        return runtime.consume_goto_target()

    def _transition_to_target(
        self,
        *,
        current_ref: CardRef,
        source_uri: str,
        target: str,
        transition_count: dict[tuple[str, str], int],
        state: SessionState,
    ) -> CardRef:
        next_ref = self._resolver.resolve_target(source_uri, target)
        return self._transition_to_ref(
            current_ref=current_ref,
            next_ref=next_ref,
            transition_count=transition_count,
            state=state,
        )

    @staticmethod
    def _transition_to_ref(
        *,
        current_ref: CardRef,
        next_ref: CardRef,
        transition_count: dict[tuple[str, str], int],
        state: SessionState,
    ) -> CardRef:
        transition_key = (current_ref.key(), next_ref.key())
        transition_count[transition_key] = transition_count.get(transition_key, 0) + 1
        if transition_count[transition_key] > 3:
            raise RuntimeError(f"Cycle detected on transition {transition_key}")
        state.history.append(current_ref.key())
        return next_ref

    @staticmethod
    def _is_recovery_retry_target(target: str) -> bool:
        normalized = target.strip().lower()
        return normalized in {"::@retry", "@retry", "::retry", "retry"}

    @staticmethod
    def _is_recovery_halt_target(target: str) -> bool:
        normalized = target.strip().lower()
        return normalized in {"::@halt", "@halt", "::halt", "halt"}

    def _render_card(self, card: Card) -> None:
        self._console.print(
            Panel(Markdown(card.raw_content), title=f"Card: {card.name}", subtitle=card.source_uri)
        )

    def _render_extraction_results(self, card: Card, extracted_outputs: dict[str, str]) -> None:
        if not extracted_outputs:
            return
        table = Table(title=f"Extraction Results: {card.name}")
        table.add_column("Variable")
        table.add_column("Value")
        for key in sorted(extracted_outputs.keys()):
            table.add_row(key, extracted_outputs[key])
        self._console.print(table)

    def _render_error(self, *, error_context: ErrorContext, next_target: str | None) -> None:
        guidance = (
            f"Next action: route to {next_target}"
            if next_target
            else "Next action: stop run"
        )
        self._console.print(
            Panel(
                "\n".join(
                    [
                        f"type: {error_context.error_type}",
                        f"message: {error_context.message}",
                        f"card: {error_context.card}",
                        f"source: {error_context.source_uri}",
                        guidance,
                    ]
                ),
                title="Execution Error",
            )
        )


def load_manifest_or_default(entry: str) -> DeckManifest:
    path = Path(entry)
    if path.suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError("Deck manifest YAML must be a key-value mapping")
        return _build_deck_manifest(
            path=path,
            data=data,
            default_entry=f"file://{path.resolve()}::Main",
            require_entry=True,
        )

    front_matter = _load_deck_front_matter(path)
    if front_matter is not None:
        return _build_deck_manifest(
            path=path,
            data=front_matter,
            default_entry=f"file://{path.resolve()}::Main",
            require_entry=False,
        )

    resolved = path.resolve()
    return DeckManifest(entry=f"file://{resolved}::Main")


def parse_var_args(raw_vars: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in raw_vars:
        if "=" not in item:
            raise ValueError(f"Invalid --var format '{item}', expected KEY=VALUE")
        key, value = item.split("=", 1)
        if not key:
            raise ValueError("Variable key cannot be empty")
        parsed[key] = value
    return parsed


def _resolve_manifest_card_ref(manifest_path: Path, card_ref: str) -> str:
    if "::" not in card_ref:
        return card_ref
    if _has_uri_scheme(card_ref):
        return card_ref
    document, card = card_ref.rsplit("::", 1)
    if document.startswith("/"):
        return f"file://{document}::{card}"
    resolved = (manifest_path.parent / document).resolve()
    return f"file://{resolved}::{card}"


def _has_uri_scheme(value: str) -> bool:
    return value.startswith("file://") or value.startswith("http://") or value.startswith("https://")


def _int_setting(value: object, *, field_name: str) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError as exc:
            raise ValueError(f"{field_name} must be an integer, got: {value}") from exc
    raise ValueError(f"{field_name} must be an integer-compatible value")


def _build_deck_manifest(
    *,
    path: Path,
    data: dict[str, object],
    default_entry: str,
    require_entry: bool,
) -> DeckManifest:
    raw_entry = data.get("entry")
    if raw_entry is None:
        if require_entry:
            raise ValueError("Manifest missing required field: entry")
        entry_target = default_entry
    else:
        entry_target = _resolve_manifest_card_ref(path, str(raw_entry))

    uri_policy_data = data.get("uri_policy", {}) or {}
    if not isinstance(uri_policy_data, dict):
        raise ValueError("uri_policy must be a mapping")
    uri_policy = URITrustPolicy(
        allow_http=bool(uri_policy_data.get("allow_http", False)),
        allowed_domains=list(uri_policy_data.get("allowed_domains", [])),
        request_timeout_seconds=_int_setting(
            uri_policy_data.get("request_timeout_seconds", 20),
            field_name="uri_policy.request_timeout_seconds",
        ),
        max_response_bytes=_int_setting(
            uri_policy_data.get("max_response_bytes", 1_000_000),
            field_name="uri_policy.max_response_bytes",
        ),
        max_fetch_retries=_int_setting(
            uri_policy_data.get("max_fetch_retries", 2),
            field_name="uri_policy.max_fetch_retries",
        ),
    )

    on_error = data.get("on_error")
    if isinstance(on_error, str) and "::" in on_error and not _has_uri_scheme(on_error):
        on_error = _resolve_manifest_card_ref(path, on_error)

    cards_value = data.get("cards", [])
    if not isinstance(cards_value, list):
        raise ValueError("cards must be a list if provided")

    return DeckManifest(
        entry=entry_target,
        cards=[str(item) for item in cards_value],
        persistence_policy=str(data.get("persistence_policy", "in-memory")),
        on_error=on_error if isinstance(on_error, str) else None,
        retry_limit=_int_setting(data.get("retry_limit", 2), field_name="retry_limit"),
        error_hop_limit=_int_setting(data.get("error_hop_limit", 5), field_name="error_hop_limit"),
        max_execution_hops=_int_setting(
            data.get("max_execution_hops", 100),
            field_name="max_execution_hops",
        ),
        expr_enabled=bool(data.get("expr_enabled", False)),
        lua_enabled=bool(data.get("lua_enabled", False)),
        uri_policy=uri_policy,
    )


def _load_deck_front_matter(path: Path) -> dict[str, object] | None:
    if path.suffix.lower() != ".md":
        return None
    text = path.read_text(encoding="utf-8")
    match = FRONT_MATTER_RE.match(text)
    if not match:
        return None
    data = yaml.safe_load(match.group(1)) or {}
    if not isinstance(data, dict):
        raise ValueError("Front matter must be a key-value mapping")
    if not any(key in data for key in DECK_CONFIG_KEYS):
        return None
    return data


def _apply_file_overrides(
    base: DeckManifest,
    source_uri: str,
    resolver: URIResolver,
) -> DeckManifest:
    front_matter = resolver.get_front_matter(source_uri)
    if not front_matter:
        return base
    # only file-scoped runtime keys; entry/cards are deck bootstrap concerns
    scoped = {
        key: value
        for key, value in front_matter.items()
        if key
        in {
            "persistence_policy",
            "on_error",
            "retry_limit",
            "error_hop_limit",
            "max_execution_hops",
            "expr_enabled",
            "lua_enabled",
            "uri_policy",
        }
    }
    if not scoped:
        return base

    uri_policy = base.uri_policy
    raw_uri_policy = scoped.get("uri_policy")
    if isinstance(raw_uri_policy, dict):
        uri_policy = URITrustPolicy(
            allow_http=bool(raw_uri_policy.get("allow_http", uri_policy.allow_http)),
            allowed_domains=list(
                raw_uri_policy.get("allowed_domains", uri_policy.allowed_domains)
            ),
            request_timeout_seconds=_int_setting(
                raw_uri_policy.get(
                    "request_timeout_seconds",
                    uri_policy.request_timeout_seconds,
                ),
                field_name="uri_policy.request_timeout_seconds",
            ),
            max_response_bytes=_int_setting(
                raw_uri_policy.get("max_response_bytes", uri_policy.max_response_bytes),
                field_name="uri_policy.max_response_bytes",
            ),
            max_fetch_retries=_int_setting(
                raw_uri_policy.get("max_fetch_retries", uri_policy.max_fetch_retries),
                field_name="uri_policy.max_fetch_retries",
            ),
        )

    on_error = base.on_error
    scoped_on_error = scoped.get("on_error")
    if isinstance(scoped_on_error, str):
        resolved = resolver.resolve_target(source_uri, scoped_on_error)
        on_error = f"{resolved.uri}::{resolved.card_name}"

    return DeckManifest(
        entry=base.entry,
        cards=base.cards,
        persistence_policy=str(scoped.get("persistence_policy", base.persistence_policy)),
        on_error=on_error,
        retry_limit=_int_setting(
            scoped.get("retry_limit", base.retry_limit),
            field_name="retry_limit",
        ),
        error_hop_limit=_int_setting(
            scoped.get("error_hop_limit", base.error_hop_limit),
            field_name="error_hop_limit",
        ),
        max_execution_hops=_int_setting(
            scoped.get("max_execution_hops", base.max_execution_hops),
            field_name="max_execution_hops",
        ),
        expr_enabled=bool(scoped.get("expr_enabled", base.expr_enabled)),
        lua_enabled=bool(scoped.get("lua_enabled", base.lua_enabled)),
        uri_policy=uri_policy,
    )


def parse_vars_file(path: str | None) -> dict[str, str]:
    if path is None:
        return {}
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("--vars-file content must deserialize to a dictionary")
    out: dict[str, str] = {}
    for key, value in data.items():
        out[str(key)] = str(value)
    return out


def build_engine(
    *,
    adapter: ACPAdapter,
    manifest_entry: str,
    console: Console,
    interactive: bool,
    initial_vars: dict[str, str],
    max_execution_hops: int | None,
    retry_limit: int | None,
    error_hop_limit: int | None,
    expr_enabled: bool | None,
) -> HyperdownEngine:
    manifest = load_manifest_or_default(manifest_entry)
    config = EngineConfig(
        interactive=interactive,
        initial_vars=initial_vars,
        max_execution_hops=max_execution_hops,
        retry_limit=retry_limit,
        error_hop_limit=error_hop_limit,
        expr_enabled=expr_enabled,
    )
    resolver = URIResolver(policy=manifest.uri_policy)
    return HyperdownEngine(adapter=adapter, resolver=resolver, console=console, config=config)
