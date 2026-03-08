from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def normalize_object_id(value: str) -> str:
    normalized = "".join(char.lower() if char.isalnum() else "_" for char in value.strip())
    while "__" in normalized:
        normalized = normalized.replace("__", "_")
    return normalized.strip("_")


@dataclass(slots=True)
class Cell:
    label: str
    variable: str
    kind: str  # "input" | "output"
    max_lines: int = 1


@dataclass(slots=True)
class NavigationLink:
    label: str
    target: str


@dataclass(slots=True)
class LuaHook:
    scope: str  # "card" | "object"
    event: str
    script: str
    object_id: str | None = None


@dataclass(slots=True)
class Card:
    name: str
    source_uri: str
    raw_content: str
    input_cells: list[Cell] = field(default_factory=list)
    output_cells: list[Cell] = field(default_factory=list)
    navigation_links: list[NavigationLink] = field(default_factory=list)
    prompt_template: str | None = None
    extract_template: str | None = None
    on_error_target: str | None = None
    lua_hooks: list[LuaHook] = field(default_factory=list)


@dataclass(slots=True)
class CardRef:
    uri: str
    card_name: str

    def key(self) -> str:
        return f"{self.uri}::{self.card_name}"


@dataclass(slots=True)
class ErrorContext:
    error_type: str
    message: str
    card: str
    source_uri: str
    cell: str | None = None

    def as_vars(self) -> dict[str, str]:
        vars_out = {
            "_error.type": self.error_type,
            "_error.message": self.message,
            "_error.card": self.card,
            "_error.sourceUri": self.source_uri,
        }
        if self.cell is not None:
            vars_out["_error.cell"] = self.cell
        return vars_out


@dataclass(slots=True)
class URITrustPolicy:
    allow_http: bool = False
    allowed_domains: list[str] = field(default_factory=list)
    request_timeout_seconds: int = 20
    max_response_bytes: int = 1_000_000
    max_fetch_retries: int = 2


@dataclass(slots=True)
class DeckManifest:
    entry: str
    cards: list[str] = field(default_factory=list)
    persistence_policy: str = "in-memory"
    on_error: str | None = None
    retry_limit: int = 2
    error_hop_limit: int = 5
    max_execution_hops: int = 100
    uri_policy: URITrustPolicy = field(default_factory=URITrustPolicy)
    expr_enabled: bool = False
    lua_enabled: bool = False


@dataclass(slots=True)
class SessionState:
    vars: dict[str, str] = field(default_factory=dict)
    history: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
