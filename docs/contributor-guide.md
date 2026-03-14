# Hyperdown Contributor Guide
## Local setup
1. Create a virtual environment:
   - `python3 -m venv .venv`
2. Install dependencies:
   - `.venv/bin/pip install -e ".[dev]"`
3. Verify baseline:
   - `task check`

## Task-centric workflow
Use Task as the primary entry point for repeated operations:
- `task lint`
- `task typecheck`
- `task test`
- `task test:integration`
- `task test:e2e`
- `task test:coverage`
- `task docs:check`
- `task check`

## Architecture map
- `src/hyperdown/cli.py`
  - Typer command surface (`hyperdown run`) and Rich diagnostics.
- `src/hyperdown/execution.py`
  - runtime loop, card transitions, prompt dispatch, extraction orchestration, error routing.
- `src/hyperdown/parser.py`
  - markdown/card parsing, cell and block extraction.
- `src/hyperdown/resolver.py`
  - card loading from relative/file/http/https URIs with policy-aware fetch behavior.
- `src/hyperdown/acp.py`
  - ACP transport abstraction, SDK path, and HTTP/SSE fallback.
- `src/hyperdown/prompting.py`
  - template interpolation and Layer 1 output-fence contract generation.
- `src/hyperdown/extractors.py`
  - Layer 1 fenced-block extraction and Layer 2 strategy-driven extraction.
- `src/hyperdown/session.py`
  - persistence policy handling (`in-memory`, `sidecar`, `write-back`).
- `src/hyperdown/models.py`
  - shared runtime contracts (`CardRef`, `DeckManifest`, `SessionState`, `ErrorContext`).

## Runtime interfaces and contracts
- ACP adapter contract:
  - engine sends rendered prompt text plus current vars and receives text response.
- Extraction contract:
  - Layer 1 (named fenced blocks) has precedence.
  - Layer 2 strategies fill missing targets from extract template directives.
- Error contract:
  - errors route through `_error.*` session vars and optional error cards.
- Navigation contract:
  - links can be in-file (`::Card`), cross-file, or URI (`<uri>::Card`).

## Testing expectations
- Unit tests: `tests/unit`
- Integration tests: `tests/integration`
- E2E tests: `tests/e2e`
- Fuzz-style parser/extractor hardening tests:
  - `tests/unit/test_fuzz_parser_extractors.py`

Before opening a PR, run:
- `task check`

## Adding new functionality
1. Add or update fixture decks under `tests/fixtures` for realistic flow coverage.
2. Add unit tests first for parser/logic edges.
3. Add integration coverage for execution flow changes.
4. Add/adjust E2E tests when CLI/runtime behavior changes.
5. Update docs and keep `task docs:check` green.
