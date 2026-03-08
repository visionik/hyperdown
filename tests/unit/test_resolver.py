from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import pytest

from hyperdown.models import CardRef, URITrustPolicy
from hyperdown.resolver import URIResolver


def test_load_card_main_falls_back_to_first_card(tmp_path: Path) -> None:
    markdown = """
# Card: Collect
[Name](:?Name)

# Card: Next
[Out](:!Out)
""".strip()
    path = tmp_path / "cards.md"
    path.write_text(markdown, encoding="utf-8")
    resolver = URIResolver(policy=URITrustPolicy())
    card = resolver.load_card(CardRef(uri=f"file://{path}", card_name="Main"))
    assert card.name == "Collect"


def test_resolve_target_variants(tmp_path: Path) -> None:
    base = f"file://{tmp_path / 'main.md'}"
    resolver = URIResolver(policy=URITrustPolicy())
    same = resolver.resolve_target(base, "::CardA")
    cross = resolver.resolve_target(base, "./other.md::CardB")
    assert same.uri == base and same.card_name == "CardA"
    assert cross.card_name == "CardB"
    assert cross.uri.startswith("file://")


def test_http_disallowed_by_default() -> None:
    resolver = URIResolver(policy=URITrustPolicy(allow_http=False))
    with pytest.raises(PermissionError):
        resolver._enforce_remote_policy(urlparse("http://example.com/demo.md"))


def test_domain_allowlist_blocks_non_matching_domain() -> None:
    resolver = URIResolver(policy=URITrustPolicy(allow_http=True, allowed_domains=["allowed.test"]))
    with pytest.raises(PermissionError):
        resolver._enforce_remote_policy(urlparse("https://blocked.test/demo.md"))
