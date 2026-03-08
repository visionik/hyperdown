from __future__ import annotations

import re

from hyperdown.models import Card, Cell, LuaHook, NavigationLink, normalize_object_id

CARD_HEADING_RE = re.compile(r"^#{1,6}\s*Card:\s*(.+?)\s*$", re.MULTILINE)
CELL_RE = re.compile(r"\[([^\]]+)\]\(:(?:(\d+))?([?!])([A-Za-z][A-Za-z0-9_]*)\)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
FENCED_BLOCK_RE = re.compile(r"```([^\n`]*)\n([\s\S]*?)\n```")

LUA_EVENT_ALIASES = {
    "on_open_card": "on_open",
}
ALLOWED_LUA_EVENTS = {"on_open", "on_change", "on_click", "on_response", "on_after_extract"}


def parse_cards(markdown: str, source_uri: str) -> dict[str, Card]:
    sections = _split_card_sections(markdown)
    cards: dict[str, Card] = {}

    for card_name, body in sections:
        input_cells: list[Cell] = []
        output_cells: list[Cell] = []
        navigation: list[NavigationLink] = []
        on_error_target: str | None = None
        lua_hooks: list[LuaHook] = []

        for label, max_lines_raw, kind_symbol, var in CELL_RE.findall(body):
            if kind_symbol == "?":
                max_lines = int(max_lines_raw) if max_lines_raw else 1
                if max_lines < 1:
                    raise ValueError(
                        f"Input cell line limit must be >= 1 for variable '{var}'"
                    )
                input_cells.append(
                    Cell(label=label, variable=var, kind="input", max_lines=max_lines)
                )
            else:
                if max_lines_raw:
                    raise ValueError(
                        f"Line limit prefix is only supported for input cells ('?'): '{label}'"
                    )
                output_cells.append(Cell(label=label, variable=var, kind="output"))

        for label, target in LINK_RE.findall(body):
            if target.startswith("::") or "::" in target:
                if label.strip().lower() == "on_error":
                    on_error_target = target
                else:
                    navigation.append(NavigationLink(label=label, target=target))

        prompt_block: str | None = None
        extract_block: str | None = None
        for block_info, block_body in _iter_fenced_blocks(body):
            if block_info == "prompt" and prompt_block is None:
                prompt_block = block_body
                continue
            if block_info == "extract" and extract_block is None:
                extract_block = block_body
                continue
            lua_hook = _parse_lua_hook(block_info=block_info, block_body=block_body)
            if lua_hook is not None:
                lua_hooks.append(lua_hook)

        cards[card_name] = Card(
            name=card_name,
            source_uri=source_uri,
            raw_content=body,
            input_cells=input_cells,
            output_cells=output_cells,
            navigation_links=navigation,
            prompt_template=prompt_block,
            extract_template=extract_block,
            on_error_target=on_error_target,
            lua_hooks=lua_hooks,
        )

    return cards


def _split_card_sections(markdown: str) -> list[tuple[str, str]]:
    matches = list(CARD_HEADING_RE.finditer(markdown))
    if not matches:
        return [("Main", markdown)]

    sections: list[tuple[str, str]] = []
    for idx, match in enumerate(matches):
        name = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown)
        sections.append((name, markdown[start:end].strip()))
    return sections


def _iter_fenced_blocks(text: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    for match in FENCED_BLOCK_RE.finditer(text):
        blocks.append((match.group(1).strip(), match.group(2).strip()))
    return blocks


def _parse_lua_hook(*, block_info: str, block_body: str) -> LuaHook | None:
    if not block_info.startswith("lua"):
        return None
    parts = block_info.split(maxsplit=1)
    if len(parts) != 2:
        raise ValueError("Lua block must include event descriptor, e.g. 'lua card:on_open'")
    descriptor = parts[1].strip()
    descriptor_parts = descriptor.split(":")
    if len(descriptor_parts) == 2 and descriptor_parts[0] == "card":
        event = _normalize_lua_event(descriptor_parts[1])
        return LuaHook(scope="card", event=event, script=block_body)
    if len(descriptor_parts) == 3 and descriptor_parts[0] == "object":
        object_id = normalize_object_id(descriptor_parts[1])
        if not object_id:
            raise ValueError("Lua object hook must include a non-empty object id")
        event = _normalize_lua_event(descriptor_parts[2])
        return LuaHook(scope="object", event=event, script=block_body, object_id=object_id)
    raise ValueError(
        "Unsupported lua descriptor; expected card:<event> or object:<object_id>:<event>"
    )


def _normalize_lua_event(event_name: str) -> str:
    normalized = LUA_EVENT_ALIASES.get(event_name.strip().lower(), event_name.strip().lower())
    if normalized not in ALLOWED_LUA_EVENTS:
        raise ValueError(f"Unsupported lua event '{event_name}'")
    return normalized
