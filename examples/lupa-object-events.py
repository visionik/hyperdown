from __future__ import annotations

import json
from dataclasses import dataclass, field

try:
    from lupa import LuaRuntime
except ImportError as exc:  # pragma: no cover - runtime dependency note for users
    raise SystemExit(
        "This example requires lupa. Install with: .venv/bin/pip install lupa"
    ) from exc


LUA_SCRIPT = r"""
handlers = {
  Main = {
    on_open_card = function(ctx, api)
      api.log("Opened card: " .. ctx.card_name)
      api.set_var("Status", "Ready")
    end,
    objects = {
      TopicField = {
        on_change = function(ctx, api)
          api.set_var("Topic", ctx.value)
          api.log("Topic updated to: " .. ctx.value)
        end
      },
      RunButton = {
        on_click = function(ctx, api)
          local topic = api.get_var("Topic") or "unknown"
          api.set_var("Prompt", "Draft a spec for: " .. topic)
          api.goto_card("Generate")
          api.log("Queued transition to Generate")
        end
      }
    }
  },
  Generate = {
    on_open_card = function(ctx, api)
      local prompt = api.get_var("Prompt") or ""
      api.set_var("LLMInput", prompt)
      api.log("Prepared LLM input for Generate")
    end
  }
}

function dispatch_event(card_name, object_id, event_name, value, api)
  local card = handlers[card_name]
  if card == nil then
    return false
  end

  local ctx = {
    card_name = card_name,
    object_id = object_id,
    event_name = event_name,
    value = value
  }

  if object_id == "" then
    local card_handler = card[event_name]
    if card_handler == nil then
      return false
    end
    card_handler(ctx, api)
    return true
  end

  local objects = card.objects or {}
  local object = objects[object_id]
  if object == nil then
    return false
  end
  local object_handler = object[event_name]
  if object_handler == nil then
    return false
  end
  object_handler(ctx, api)
  return true
end
"""


@dataclass(slots=True)
class RuntimeState:
    current_card: str
    vars: dict[str, str] = field(default_factory=dict)
    next_card: str | None = None
    logs: list[str] = field(default_factory=list)


@dataclass(slots=True)
class HyperObject:
    object_id: str
    card_name: str
    kind: str  # "button" | "field"


@dataclass(slots=True)
class Event:
    card_name: str
    event_name: str  # "on_open_card" | "on_click" | "on_change"
    object_id: str | None = None
    value: str | None = None


class ScriptHostAPI:
    """Small capability surface exposed to Lua handlers."""

    def __init__(self, state: RuntimeState) -> None:
        self._state = state

    def get_var(self, name: str) -> str | None:
        return self._state.vars.get(name)

    def set_var(self, name: str, value: str) -> None:
        self._state.vars[name] = value

    def goto_card(self, card_name: str) -> None:
        self._state.next_card = card_name

    def log(self, message: str) -> None:
        self._state.logs.append(message)


class ObjectRegistry:
    def __init__(self) -> None:
        self._objects: dict[tuple[str, str], HyperObject] = {}

    def add(self, obj: HyperObject) -> None:
        self._objects[(obj.card_name, obj.object_id)] = obj

    def exists(self, card_name: str, object_id: str) -> bool:
        return (card_name, object_id) in self._objects


class LupaEventEngine:
    def __init__(self, *, lua_script: str, state: RuntimeState, registry: ObjectRegistry) -> None:
        self._state = state
        self._registry = registry
        self._api = ScriptHostAPI(state)
        self._lua = LuaRuntime(unpack_returned_tuples=True)
        self._lua.execute(lua_script)
        self._dispatch = self._lua.globals().dispatch_event

    def dispatch(self, event: Event) -> bool:
        if event.object_id is not None and not self._registry.exists(
            event.card_name, event.object_id
        ):
            raise KeyError(
                f"Unknown object '{event.object_id}' on card '{event.card_name}'"
            )

        handled = bool(
            self._dispatch(
                event.card_name,
                event.object_id or "",
                event.event_name,
                event.value or "",
                self._api,
            )
        )
        if self._state.next_card:
            self._state.current_card = self._state.next_card
            self._state.next_card = None
        return handled


def main() -> None:
    state = RuntimeState(current_card="Main", vars={"Topic": "fallback"})
    registry = ObjectRegistry()
    registry.add(HyperObject(object_id="TopicField", card_name="Main", kind="field"))
    registry.add(HyperObject(object_id="RunButton", card_name="Main", kind="button"))
    engine = LupaEventEngine(lua_script=LUA_SCRIPT, state=state, registry=registry)

    scenario = [
        Event(card_name="Main", event_name="on_open_card"),
        Event(
            card_name="Main",
            object_id="TopicField",
            event_name="on_change",
            value="LLM-safe event scripting",
        ),
        Event(card_name="Main", object_id="RunButton", event_name="on_click"),
        Event(card_name="Generate", event_name="on_open_card"),
    ]

    for item in scenario:
        handled = engine.dispatch(item)
        print(
            f"{item.card_name}:{item.object_id or 'card'}:{item.event_name} handled={handled}"
        )

    print("\nFinal runtime state:")
    print(
        json.dumps(
            {
                "current_card": state.current_card,
                "vars": state.vars,
                "logs": state.logs,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
