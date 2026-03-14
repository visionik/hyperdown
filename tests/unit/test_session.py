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


def test_write_back_policy_invokes_hook_and_persists_sidecar(tmp_path: Path) -> None:
    entry = f"file://{tmp_path / 'entry.md'}"
    observed: dict[str, SessionState] = {}

    def _hook(entry_uri: str, state: SessionState) -> None:
        observed[entry_uri] = state

    store = SessionStore(
        persistence_policy="write-back",
        entry_uri=entry,
        write_back_hook=_hook,
    )
    state = SessionState(vars={"C": "3"}, history=["card"], errors=[{"msg": "x"}])
    store.save(state)
    loaded = store.load()
    assert observed[entry].vars["C"] == "3"
    assert loaded.vars["C"] == "3"
    assert loaded.history == ["card"]
    assert loaded.errors == [{"msg": "x"}]
