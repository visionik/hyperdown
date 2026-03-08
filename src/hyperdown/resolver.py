from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import ParseResult, urlparse

import requests
import yaml

from hyperdown.models import Card, CardRef, URITrustPolicy
from hyperdown.parser import parse_cards

FRONT_MATTER_RE = re.compile(r"\A---\s*\n([\s\S]*?)\n---\s*(?:\n|$)")


class URIResolver:
    def __init__(self, policy: URITrustPolicy) -> None:
        self._policy = policy
        self._cache: dict[str, str] = {}
        self._card_cache: dict[str, dict[str, Card]] = {}
        self._front_matter_cache: dict[str, dict[str, object]] = {}

    def set_policy(self, policy: URITrustPolicy) -> None:
        self._policy = policy

    def get_front_matter(self, uri: str) -> dict[str, object]:
        normalized_uri = self._resolve_document_uri(uri, None)
        self._load_cards(normalized_uri)
        return self._front_matter_cache.get(normalized_uri, {})

    def resolve_target(self, current_uri: str, target: str) -> CardRef:
        if target.startswith("::"):
            return CardRef(uri=current_uri, card_name=target[2:])
        if "::" in target:
            document_uri, card_name = target.rsplit("::", 1)
            resolved_uri = self._resolve_document_uri(document_uri, current_uri)
            return CardRef(uri=resolved_uri, card_name=card_name)
        return CardRef(uri=current_uri, card_name=target)

    def load_card(self, ref: CardRef, *, base_uri: str | None = None) -> Card:
        uri = self._resolve_document_uri(ref.uri, base_uri)
        cards = self._load_cards(uri)
        if ref.card_name not in cards:
            if ref.card_name == "Main" and cards:
                return next(iter(cards.values()))
            available = ", ".join(sorted(cards.keys()))
            raise KeyError(f"Card '{ref.card_name}' not found in {uri}. Available: {available}")
        return cards[ref.card_name]

    def _load_cards(self, uri: str) -> dict[str, Card]:
        if uri in self._card_cache:
            return self._card_cache[uri]
        text = self._load_document(uri)
        body, front_matter = _split_front_matter(text)
        self._front_matter_cache[uri] = front_matter
        cards = parse_cards(body, source_uri=uri)
        self._card_cache[uri] = cards
        return cards

    def _resolve_document_uri(self, raw_uri: str, base_uri: str | None) -> str:
        parsed = urlparse(raw_uri)
        if parsed.scheme in ("http", "https", "file"):
            return raw_uri
        if raw_uri.startswith("/"):
            return f"file://{raw_uri}"
        if base_uri is None:
            return f"file://{Path(raw_uri).resolve()}"

        base_parsed = urlparse(base_uri)
        if base_parsed.scheme in ("http", "https"):
            base_root = base_uri.rsplit("/", 1)[0]
            return f"{base_root}/{raw_uri}"

        base_path = Path(base_uri.replace("file://", ""))
        if base_path.is_file():
            resolved = (base_path.parent / raw_uri).resolve()
        else:
            resolved = (base_path / raw_uri).resolve()
        return f"file://{resolved}"

    def _load_document(self, uri: str) -> str:
        if uri in self._cache:
            return self._cache[uri]
        parsed = urlparse(uri)
        if parsed.scheme == "file":
            text = Path(parsed.path).read_text(encoding="utf-8")
        elif parsed.scheme in ("http", "https"):
            self._enforce_remote_policy(parsed)
            text = self._fetch_remote(uri)
        else:
            raise ValueError(f"Unsupported URI scheme: {parsed.scheme}")
        self._cache[uri] = text
        return text

    def _enforce_remote_policy(self, parsed: ParseResult) -> None:
        if parsed.scheme == "http" and not self._policy.allow_http:
            raise PermissionError("http:// is disabled by URI trust policy")
        allowed = self._policy.allowed_domains
        if allowed and parsed.hostname not in allowed:
            raise PermissionError(f"Domain not allowed by URI trust policy: {parsed.hostname}")

    def _fetch_remote(self, uri: str) -> str:
        errors: list[Exception] = []
        for _ in range(self._policy.max_fetch_retries + 1):
            try:
                response = requests.get(uri, timeout=self._policy.request_timeout_seconds)
                response.raise_for_status()
                body = response.text
                if len(body.encode("utf-8")) > self._policy.max_response_bytes:
                    raise ValueError("Remote response exceeds max_response_bytes policy")
                return body
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
        raise RuntimeError(f"Remote fetch failed after retries: {errors[-1]}")


def _split_front_matter(text: str) -> tuple[str, dict[str, object]]:
    match = FRONT_MATTER_RE.match(text)
    if not match:
        return text, {}
    parsed = yaml.safe_load(match.group(1)) or {}
    if not isinstance(parsed, dict):
        return text, {}
    body = text[match.end() :]
    return body, parsed
