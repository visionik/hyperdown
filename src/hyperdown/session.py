from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hyperdown.models import SessionState


@dataclass(slots=True)
class SessionStore:
    persistence_policy: str
    entry_uri: str
    write_back_hook: Callable[[str, SessionState], None] | None = None

    def load(self) -> SessionState:
        if self.persistence_policy not in {"sidecar", "write-back"}:
            return SessionState()
        path = self._sidecar_path()
        if not path.exists():
            return SessionState()
        data = json.loads(path.read_text(encoding="utf-8"))
        vars_data = data.get("vars", {})
        history = data.get("history", [])
        errors = data.get("errors", [])
        return SessionState(vars=vars_data, history=history, errors=errors)

    def save(self, state: SessionState) -> None:
        if self.persistence_policy not in {"sidecar", "write-back"}:
            return
        path = self._sidecar_path()
        payload = {
            "vars": state.vars,
            "history": state.history,
            "errors": state.errors,
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        if self.persistence_policy == "write-back" and self.write_back_hook is not None:
            self.write_back_hook(self.entry_uri, state)

    def _sidecar_path(self) -> Path:
        clean_path = self.entry_uri.replace("file://", "")
        return Path(f"{clean_path}.session.json")
