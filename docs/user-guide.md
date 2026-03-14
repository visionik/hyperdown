# Hyperdown User Guide
## What Hyperdown is for
Hyperdown is a markdown-native card runtime for iterative ACP-backed workflows. You define cards with input/output cells, prompt/extract blocks, and links; the runtime executes the stack while carrying session variables.

## Core card syntax
Input cell:
- `[Topic](:?Topic)`

Multi-line input cell:
- `[Notes](:3?Notes)`

Output cell:
- `[Draft](:!Draft)`

Navigation links:
- In-file: `[Next](::Extract)`
- Cross-file: `[Go](./cards.hd.md::Collect)`
- URI: `[Go](https://example.test/cards.hd.md::Collect)`

Error route link:
- `[on_error](::Err)`

Prompt block:
- ```prompt ... ```

Extract block:
- ```extract ... ```

## Deck manifest options
Hyperdown supports:
- front matter in `.hd.md`
- sidecar YAML (`deck.hd.yaml`)

Common keys:
- `entry`
- `persistence_policy` (`in-memory`, `sidecar`, `write-back`)
- `on_error`
- `retry_limit`
- `error_hop_limit`
- `max_execution_hops`
- `expr_enabled`
- `uri_policy`

## URI linking and trust policy
Supported URI types:
- relative file paths
- `file://`
- `https://` (default allowed)
- `http://` (requires `uri_policy.allow_http: true`)

Trust controls:
- `allowed_domains`
- `request_timeout_seconds`
- `max_response_bytes`
- `max_fetch_retries`

## Prompt and extract templates
Prompt interpolation:
- `{{VarName}}`

Extract strategies:
- anchor template: `Root: {{RootCause}}`
- regex: `{{RootCause|regex:Root: (.+)}}`
- jsonpath/jmespath: `{{Confidence|jsonpath:analysis.confidence}}`
- expr (policy gated): `{{Part|expr:response[0:20]}}`

Layered behavior:
- Layer 1 fenced block extraction runs first.
- Layer 2 extract template fills missing outputs.

## Error cards and recovery actions
On failure, Hyperdown injects:
- `_error.type`
- `_error.message`
- `_error.card`
- `_error.sourceUri`

Recovery link targets:
- halt: `::@halt` (or `::halt`)
- retry failed card: `::@retry` (or `::retry`)
- branch: normal card link (for example `::Fallback`)

## Runnable examples
Run basic:
- `.venv/bin/hyperdown run examples/basic/basic.hd.md --acp-mock --non-interactive --vars-file examples/basic/vars.yaml --json`

Run local multi-file fixture:
- `.venv/bin/hyperdown run tests/fixtures/local-multifile/deck.hd.md --acp-mock --non-interactive --vars-file tests/fixtures/local-multifile/vars.yaml --json`

## Troubleshooting
- Missing input in batch mode:
  - provide `--var KEY=VALUE` or `--vars-file`
  - remove `--non-interactive` to allow prompts
- URI trust failures:
  - check `allow_http` and `allowed_domains` in manifest policy
- Extraction mismatch:
  - inspect `_raw_response`
  - ensure expected fence names match output variable names
- Error loop/cycle:
  - tune `retry_limit` and `error_hop_limit`
  - use `::@halt` or branch recovery in error cards
