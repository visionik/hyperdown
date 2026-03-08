# Hyperdown Examples
This directory contains runnable sample card stacks using YAML front matter deck configuration.

## Basic single-turn
- Entry file: `examples/basic/basic.hd.md`

Run:
- `.venv/bin/hyperdown run examples/basic/basic.hd.md --acp-mock --non-interactive --vars-file examples/basic/vars.yaml --json`

## Iterative multi-turn loop
- Entry file: `examples/iterative/loop.hd.md`

Run:
- `.venv/bin/hyperdown run examples/iterative/loop.hd.md --acp-mock --non-interactive --vars-file examples/iterative/vars.yaml --json`

## Front matter deck configuration
- Single-file front matter deck: `examples/frontmatter/single-frontmatter.hd.md`
- Multi-file front matter deck entry: `examples/frontmatter/deck-frontmatter.hd.md`

Run single-file:
- `.venv/bin/hyperdown run examples/frontmatter/single-frontmatter.hd.md --acp-mock --non-interactive --vars-file examples/frontmatter/vars.yaml --json`

Run multi-file:
- `.venv/bin/hyperdown run examples/frontmatter/deck-frontmatter.hd.md --acp-mock --non-interactive --vars-file examples/frontmatter/vars.yaml --json`

## make-spec interview workflow
- Entry file: `examples/make-spec/make-spec.hd.md`

Run:
- `.venv/bin/hyperdown run examples/make-spec/make-spec.hd.md --acp-mock --non-interactive --vars-file examples/make-spec/vars.yaml --json`

## Lupa object/event model (HyperCard-like)
- Script file: `examples/lupa-object-events.py`
- This demonstrates:
  - card-level handlers (`on_open_card`)
  - object-level handlers (`on_change` and `on_click`)
  - a constrained Python host API (`get_var`, `set_var`, `goto_card`, `log`)

Install dependency:
- `.venv/bin/pip install lupa`

Run:
- `.venv/bin/python examples/lupa-object-events.py`

## Inline Lua hooks in `.hd.md` cards
- Fenced Lua deck examples:
  - `example-lua-fenced.hd.md` (fenced code blocks)
  - `example_lua.hd.md` (plain-text annotation style draft)
- Supported event descriptors:
  - `lua card:on_open` (alias: `on_open_card`)
  - `lua card:on_response`
  - `lua card:on_after_extract`
  - `lua object:<object_id>:on_change`
  - `lua object:<object_id>:on_click`
