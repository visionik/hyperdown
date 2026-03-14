# Hyperdown
Hyperdown is a Python CLI runtime for iterative card-stack LLM workflows.

## Quick start
1. Create environment:
   - `python3 -m venv .venv`
2. Install deps:
   - `.venv/bin/pip install -e ".[dev]"`
3. Run tests:
   - `task check`
4. Run CLI:
   - `.venv/bin/hyperdown run path/to/deck.hd.md --vars-file vars.json --acp-mock`

## Documentation
- User guide: `docs/user-guide.md`
- Contributor guide: `docs/contributor-guide.md`
- Release process: `docs/release-process.md`
- Validate docs examples/coverage: `task docs:check`

## CLI
- `hyperdown run <entry>` where `<entry>` is:
  - a markdown card file (`.hd.md`) with optional YAML front matter deck settings.

## Notes
- Extraction `expr` strategy is disabled by default.
- `https://` remote loading is allowed by default; `http://` is opt-in.
- ACP SDK mode example:
  - `.venv/bin/hyperdown run deck.hd.md --acp-agent-command python --acp-agent-arg /abs/path/to/agent.py`
