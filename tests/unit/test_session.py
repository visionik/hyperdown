from __future__ import annotations

from pathlib import Path

from hyperdown.models import SessionState
from hyperdown.session import SessionStore


def test_sidecar_save_and_load_roundtrip(tmp_path: Path) -> None:
    entry = f"file://{tmp_path / 'entry.md'}"
    store = SessionStore(persistence_policy="sidecar", entry_uri=entry)
    state = SessionState(vars={"A": "1"}, history=["x"], errors=[{"e": "err"}])
    store.save(state)
    loaded = store.load()
    assert loaded.vars["A"] == "1"
    assert loaded.history == ["x"]
    assert loaded.errors[0]["e"] == "err"


def test_in_memory_policy_skips_sidecar_io(tmp_path: Path) -> None:
    entry = f"file://{tmp_path / 'entry.md'}"
    store = SessionStore(persistence_policy="in-memory", entry_uri=entry)
    state = SessionState(vars={"B": "2"})
    store.save(state)
    loaded = store.load()
    assert loaded.vars == {}
