import pytest

from hyperdown.parser import parse_cards


def test_parse_cards_extracts_cells_and_blocks() -> None:
    markdown = """
# Card: Collect
[Topic](:?Topic)
[Draft](:!Draft)
[Next](::Extract)

```prompt
Write about {{Topic}}.
```

# Card: Extract
[Draft](:!Draft)
```extract
```Draft
{{Draft}}
```
```
"""
    cards = parse_cards(markdown, source_uri="file:///tmp/sample.md")
    collect = cards["Collect"]
    assert [c.variable for c in collect.input_cells] == ["Topic"]
    assert collect.input_cells[0].max_lines == 1
    assert [c.variable for c in collect.output_cells] == ["Draft"]
    assert collect.prompt_template == "Write about {{Topic}}."
    assert collect.navigation_links[0].target == "::Extract"


def test_parse_cards_default_main_when_no_card_heading() -> None:
    cards = parse_cards("[Name](:?Name)", source_uri="file:///tmp/single.md")
    assert "Main" in cards


def test_parse_cards_supports_input_line_limit_prefix() -> None:
    markdown = """
# Card: Main
[Features](:6?Features)
"""
    cards = parse_cards(markdown, source_uri="file:///tmp/sample.md")
    main = cards["Main"]
    assert [c.variable for c in main.input_cells] == ["Features"]
    assert main.input_cells[0].max_lines == 6


def test_parse_cards_rejects_line_limit_on_output_cells() -> None:
    markdown = """
# Card: Main
[Draft](:3!Draft)
"""
    with pytest.raises(ValueError) as exc:
        parse_cards(markdown, source_uri="file:///tmp/sample.md")
    assert "only supported for input cells" in str(exc.value)


def test_parse_cards_extracts_lua_hooks_with_alias_normalization() -> None:
    markdown = """
# Card: Main
[Topic Field](:?topic)

```lua card:on_open_card
hd.log("opened")
```

```lua object:Topic Field:on_change
hd.topic = event.value
```
"""
    cards = parse_cards(markdown, source_uri="file:///tmp/sample.md")
    hooks = cards["Main"].lua_hooks
    assert len(hooks) == 2
    assert hooks[0].scope == "card"
    assert hooks[0].event == "on_open"
    assert hooks[1].scope == "object"
    assert hooks[1].object_id == "topic_field"
    assert hooks[1].event == "on_change"


def test_parse_cards_rejects_unsupported_lua_event() -> None:
    markdown = """
# Card: Main
```lua card:on_unsupported
hd.log("oops")
```
"""
    with pytest.raises(ValueError) as exc:
        parse_cards(markdown, source_uri="file:///tmp/sample.md")
    assert "Unsupported lua event" in str(exc.value)
