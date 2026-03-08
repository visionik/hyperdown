from __future__ import annotations

from pathlib import Path

import pytest

from hyperdown.models import CardRef, URITrustPolicy
from hyperdown.resolver import URIResolver


class _DummyGetResponse:
    def __init__(self, text: str) -> None:
        self.text = text

    def raise_for_status(self) -> None:
        return None


def test_fetch_remote_success(monkeypatch: pytest.MonkeyPatch) -> None:
    resolver = URIResolver(policy=URITrustPolicy(allow_http=True))

    def _fake_get(url: str, timeout: int) -> _DummyGetResponse:
        return _DummyGetResponse("# Card: Main\n[Name](:?Name)")

    monkeypatch.setattr("hyperdown.resolver.requests.get", _fake_get)
    out = resolver._fetch_remote("http://example.test/cards.md")
    assert "Card: Main" in out


def test_fetch_remote_rejects_oversized_response(monkeypatch: pytest.MonkeyPatch) -> None:
    resolver = URIResolver(
        policy=URITrustPolicy(allow_http=True, max_response_bytes=5, max_fetch_retries=0)
    )

    def _fake_get(url: str, timeout: int) -> _DummyGetResponse:
        return _DummyGetResponse("0123456789")

    monkeypatch.setattr("hyperdown.resolver.requests.get", _fake_get)
    with pytest.raises(RuntimeError):
        resolver._fetch_remote("http://example.test/cards.md")


def test_load_document_rejects_unsupported_scheme() -> None:
    resolver = URIResolver(policy=URITrustPolicy())
    with pytest.raises(ValueError):
        resolver._load_document("ftp://example.test/cards.md")


def test_load_card_raises_for_missing_non_main_card(tmp_path: Path) -> None:
    path = tmp_path / "cards.md"
    path.write_text("# Card: Main\n[Name](:?Name)", encoding="utf-8")
    resolver = URIResolver(policy=URITrustPolicy())
    with pytest.raises(KeyError):
        resolver.load_card(CardRef(uri=f"file://{path}", card_name="Unknown"))


def test_resolve_document_uri_with_http_base() -> None:
    resolver = URIResolver(policy=URITrustPolicy())
    resolved = resolver._resolve_document_uri("./next.md", "https://example.test/a/main.md")
    assert resolved == "https://example.test/a/./next.md"


def test_resolve_document_uri_with_file_base(tmp_path: Path) -> None:
    base = tmp_path / "base.md"
    base.write_text("# Card: Main", encoding="utf-8")
    resolver = URIResolver(policy=URITrustPolicy())
    resolved = resolver._resolve_document_uri("./next.md", f"file://{base}")
    assert resolved.startswith("file://")
