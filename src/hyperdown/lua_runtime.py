from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from rich.console import Console

from hyperdown.models import Card, SessionState, normalize_object_id


class LuaHookRuntime(Protocol):
    def dispatch(
        self,
        *,
        card: Card,
        scope: str,
        event: str,
        object_id: str | None = None,
        value: str | None = None,
        response: str | None = None,
    ) -> None: ...

    def consume_goto_target(self) -> str | None: ...


class LuaRuntimeUnavailableError(RuntimeError):
    pass


@dataclass(slots=True)
class _RuntimeEvent:
    name: str
    card: str
    object_id: str | None = None
    value: str | None = None
    response: str | None = None


class LupaLuaHookRuntime:
    def __init__(self, *, state: SessionState, console: Console) -> None:
        try:
            from lupa import LuaRuntime  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - depends on optional runtime dependency
            raise LuaRuntimeUnavailableError(
                "Lua support requires lupa. Install with: .venv/bin/pip install lupa"
            ) from exc
        self._state = state
        self._console = console
        self._next_card: str | None = None
        self._card_name = ""
        self._event = _RuntimeEvent(name="", card="")
        self._lua = LuaRuntime(unpack_returned_tuples=True)
        self._lua.globals()["_py_get_var"] = self._py_get_var
        self._lua.globals()["_py_set_var"] = self._py_set_var
        self._lua.globals()["_py_log"] = self._py_log
        self._lua.globals()["_py_goto"] = self._py_goto
        self._lua.globals()["_py_get_card_field"] = self._py_get_card_field
        self._lua.globals()["_py_get_event_field"] = self._py_get_event_field
        self._lua.execute(_LUA_BRIDGE_BOOTSTRAP)

    def dispatch(
        self,
        *,
        card: Card,
        scope: str,
        event: str,
        object_id: str | None = None,
        value: str | None = None,
        response: str | None = None,
    ) -> None:
        normalized_object_id = normalize_object_id(object_id or "") if object_id else None
        self._card_name = card.name
        self._event = _RuntimeEvent(
            name=event,
            card=card.name,
            object_id=normalized_object_id,
            value=value,
            response=response,
        )
        for hook in card.lua_hooks:
            if hook.scope != scope or hook.event != event:
                continue
            if scope == "object" and hook.object_id != normalized_object_id:
                continue
            self._lua.execute(hook.script)

    def consume_goto_target(self) -> str | None:
        target = self._next_card
        self._next_card = None
        return target

    def _py_get_var(self, name: str) -> str | None:
        return self._state.vars.get(str(name))

    def _py_set_var(self, name: str, value: object) -> None:
        self._state.vars[str(name)] = str(value)

    def _py_log(self, message: object) -> None:
        self._console.log(str(message))

    def _py_goto(self, card_name: str) -> None:
        self._next_card = str(card_name)

    def _py_get_card_field(self, key: str) -> str:
        normalized = str(key).lower()
        if normalized in {"name", "id"}:
            return self._card_name
        return ""

    def _py_get_event_field(self, key: str) -> str:
        normalized = str(key).lower()
        if normalized == "name":
            return self._event.name
        if normalized == "card":
            return self._event.card
        if normalized in {"object", "object_id"}:
            return self._event.object_id or ""
        if normalized == "value":
            return self._event.value or ""
        if normalized == "response":
            return self._event.response or ""
        return ""


def build_lua_runtime(*, state: SessionState, console: Console) -> LuaHookRuntime:
    return LupaLuaHookRuntime(state=state, console=console)


_LUA_BRIDGE_BOOTSTRAP = """
local hd_reserved = {}
hd_reserved.get = function(name)
  return _py_get_var(name)
end
hd_reserved.set = function(name, value)
  _py_set_var(name, value)
end
hd_reserved.log = function(message)
  _py_log(message)
end
hd_reserved.goto = function(card_name)
  _py_goto(card_name)
end
hd_reserved.card = setmetatable({}, {
  __index = function(_, key)
    return _py_get_card_field(key)
  end
})
hd = setmetatable({}, {
  __index = function(_, key)
    local reserved = hd_reserved[key]
    if reserved ~= nil then
      return reserved
    end
    return _py_get_var(key)
  end,
  __newindex = function(_, key, value)
    if hd_reserved[key] ~= nil then
      error("cannot overwrite reserved hd key: " .. tostring(key))
    end
    _py_set_var(key, value)
  end
})
event = setmetatable({}, {
  __index = function(_, key)
    return _py_get_event_field(key)
  end
})
"""
