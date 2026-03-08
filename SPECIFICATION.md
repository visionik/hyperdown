# Hyperdown Specification
## Overview
Hyperdown is a Hypercard-inspired, markdown-native form/programming system for orchestrating LLM workflows through ACP. Hyperdown MUST support gathering structured input from markdown cards, rendering prompt templates, sending requests through ACP, and extracting structured values back into cards.

Primary use cases:
- Authors MUST be able to define reusable template stacks in markdown.
- Users MUST be able to run stacks from a CLI, either interactively or non-interactively.
- Responses MUST be transformed into named cell values through deterministic extraction rules.

Canonical execution model:
- Hyperdown MUST support iterative card-stack loops, not only single-pass flows.
- A stack MAY repeatedly cycle through this pattern:
  - input card(s) → output/prompt assembly → LLM call via ACP → response capture → extraction card(s) → next input card(s) → output/prompt assembly → LLM call via ACP → response capture → extraction card(s) → ...
- The loop MUST continue until an explicit termination condition is reached (halt action, terminal card, unrecoverable error, or configured retry/hop cap).

Example iterative stack (two cycles):
- Cycle 1:
  - `intake.md::CollectRequirements` (input card)
  - `draft.md::DraftPrompt` (prompt/output assembly card)
  - ACP LLM call
  - `extract.md::ExtractDraft` (extraction card writes `Draft`, `OpenQuestions`)
- Cycle 2:
  - `refine.md::ClarifyQuestions` (input card consumes `OpenQuestions`)
  - `finalize.md::FinalizePrompt` (prompt/output assembly card)
  - ACP LLM call
  - `extract.md::ExtractFinal` (extraction card writes `FinalSpec`)
- Termination:
  - `done.md::Complete` terminal card, or configured halt policy.

In scope for this specification:
- CLI runtime, card parsing, navigation, prompt rendering, ACP transport, response extraction, session management, and error cards.
- Multi-file and URI-based card linking (`file://`, relative paths, `http://`, `https://`).

Out of scope for initial implementation:
- GUI/web editor.
- Non-ACP direct LLM providers (unless added behind interface later).
- Packaging and distribution beyond GitHub release assets (MVP scope).

## Requirements
## Functional Requirements
- Hyperdown MUST use Python.
- Hyperdown MUST provide a CLI as the primary interface.
- Hyperdown MUST use Rich for core CLI rendering (markdown, styled output, and diagnostics).
- Hyperdown MAY provide an optional Textual TUI layer after CLI stability is reached.
- Hyperdown MUST support Smartdown-style cell syntax for input/output cells.
- Hyperdown MUST support card navigation in-file (`::CardName`) and cross-file/remote (`<uri>::CardName`).
- Hyperdown MUST support URI resolution for `file://`, relative filesystem paths, `http://`, and `https://`.
- Hyperdown MUST maintain implicit session state across card transitions in a run.
- Hyperdown MUST support prompt templating with variable interpolation (`{{VarName}}`).
- Hyperdown MUST support extraction through:
  - Layer 1: named fenced blocks from LLM output.
  - Layer 2: extraction templates with pluggable strategies (literal anchors, regex, JSONPath/JMESPath, expression evaluator).
- Hyperdown MUST support first-class extraction cards in LLM return paths.
- Hyperdown MUST support dedicated error cards and route execution errors to those cards when configured.
- Hyperdown MUST expose interactive mode by default and MAY accept `--vars` for non-interactive batch input.
- Hyperdown MUST integrate with ACP using the official Python SDK when available, and SHOULD provide HTTP/SSE fallback.
- Hyperdown MUST allow per-deck session persistence policy via manifest.
- Hyperdown MUST support multi-turn iterative stacks where extraction results feed subsequent input/output cards across repeated LLM calls.

## Non-Functional Requirements
- The runtime MUST produce deterministic extraction results for identical input/state/response.
- The CLI MUST provide actionable, card-specific errors including card URI/name and variable context when available.
- The system SHOULD stream ACP response tokens/events when ACP supports streaming.
- The system SHOULD cache remote URI card content for a run to avoid inconsistent mid-run reloads.
- The implementation SHOULD prioritize modularity with explicit interfaces between parser, executor, ACP adapter, and extractors.
- The runtime MUST enforce bounded recovery behavior:
  - Maximum retry attempts per failing card MUST default to `2` and MUST be configurable.
  - Maximum error-card recovery hops per run MUST default to `5` and MUST be configurable.
  - Navigation/recovery cycles MUST be detected and MUST hard-fail with actionable diagnostics.

## Security and Safety Requirements
- Expression-based extraction (`expr`) MUST be disabled by default.
- When enabled, `expr` execution MUST run in a sandbox with:
  - no filesystem access,
  - no network access,
  - no subprocess/system-call access,
  - strict CPU/time limit,
  - strict memory limit.
- Remote URI loading MUST enforce transport and trust rules:
  - `https://` MUST be allowed by default.
  - `http://` MUST be opt-in only.
  - Operators SHOULD support domain allowlists and optional content pinning (checksum/version pin).
  - Fetch operations MUST enforce size limits, timeout limits, and retry limits.
- Security-relevant failures (sandbox violation, URI policy violation, timeout overflow) MUST route through error handling with `_error.*` context.

## Manifest and Card Contract Requirements
- A deck manifest (`deck.hd.yaml`) MUST support:
  - `entry` (`<uri>::<CardName>`)
  - `cards` (optional explicit card URI list)
  - persistence policy
  - default error card routing
- Cards MUST support:
  - Inputs (`:?Var`)
  - Outputs (`:!Var`)
  - `prompt` block (optional)
  - `extract` block (optional)
  - optional per-card error route override
- Cards MUST NOT require both prompt and extract blocks; either MAY exist depending on role.

## Architecture
## High-Level Components
- CLI Layer
  - Command parsing and mode selection (interactive vs `--vars`).
- Rich Presentation Layer
  - Markdown rendering, structured output, prompts, and diagnostics in terminal-first workflows.
- Optional Textual TUI Layer
  - Card-stack navigation UI for interactive workflows without changing core execution contracts.
- Loader and Resolver
  - Parse markdown cards.
  - Resolve card references and URI content.
- Session Engine
  - Own variable state, lifecycle, persistence policy hooks.
- Prompt Engine
  - Render prompt templates from session variables.
- ACP Adapter
  - Provider interface and ACP implementation(s).
- Extraction Engine
  - Layered extraction orchestration.
  - Plugin strategy registry (regex, anchors, JSONPath/JMESPath, expression).
- Navigation and Execution Engine
  - Transition between cards.
  - Invoke ACP and extraction where needed.
  - Support repeated multi-turn cycles where extracted variables become inputs for later prompt/output cards.
- Error Routing Engine
  - Build `_error.*` context and route to error cards.
- Diagnostics and Logging
  - Structured execution events for debugging and test assertions.

## Key Data Contracts
- CardRef: `{ uri, cardName }`
- SessionState: `{ vars, metadata, history, errors }`
- ErrorContext:
  - `_error.type`
  - `_error.message`
  - `_error.card`
  - `_error.cell`
  - `_error.sourceUri`
- ExtractionSpec:
  - strategy (`fenced`, `template-anchor`, `regex`, `jsonpath`, `expr`)
  - target variable
  - strategy configuration

## Implementation Plan
### Phase 1: Foundation and Contracts (depends on: none)
#### Subphase 1.1: Project setup and interface contracts (depends on: none)
- Task 1.1.1: Initialize Python CLI project skeleton with clear module boundaries (CLI, parser, executor, adapter, extractors).
  - Dependencies: none
  - Acceptance criteria: Project builds; command entrypoint executes help output; modules compile.
- Task 1.1.1a: Implement Typer-based command structure and Rich console bootstrap for output rendering.
  - Dependencies: Task 1.1.1
  - Acceptance criteria: CLI commands run via Typer and render styled/help output via Rich.
- Task 1.1.2: Define core interfaces/types (CardRef, SessionState, ACPClient interface, extractor strategy interface, error context contract).
  - Dependencies: Task 1.1.1a
  - Acceptance criteria: Types are documented and imported by all runtime modules.
- Task 1.1.3: Add Taskfile targets for repeatable workflows (`task lint`, `task test`, `task check`, `task build`).
  - Dependencies: Task 1.1.1
  - Acceptance criteria: `task --list` shows documented tasks; all tasks run locally.
- Task 1.1.4: Subphase 1.1 testing gate.
  - Dependencies: Tasks 1.1.1-1.1.3 and Task 1.1.1a
  - Acceptance criteria: Unit tests for contract validation and CLI bootstrap pass; lint/typecheck pass.

#### Subphase 1.2: Markdown parser and card model (depends on: Subphase 1.1)
- Task 1.2.1: Implement parser for Smartdown-style cells and card sections.
  - Dependencies: Subphase 1.1
  - Acceptance criteria: Parser extracts card names, input cells, output cells, prompt blocks, extract blocks.
- Task 1.2.2: Implement card navigation reference parsing (`::CardName`, `<uri>::CardName`).
  - Dependencies: Task 1.2.1
  - Acceptance criteria: Parser normalizes references into CardRef structures.
- Task 1.2.3: Implement URI resolver for relative paths, `file://`, `http://`, `https://` with in-run cache.
  - Dependencies: Task 1.2.2
  - Acceptance criteria: Resolver loads local and remote card files with deterministic cache behavior.
- Task 1.2.4: Subphase 1.2 testing gate.
  - Dependencies: Tasks 1.2.1-1.2.3
  - Acceptance criteria: Parser and resolver tests pass (normal, edge, and error cases); coverage thresholds satisfied.

#### Phase 1 completion testing gate
- Task 1.P.1: Execute full Phase 1 validation suite.
  - Dependencies: Subphases 1.1 and 1.2
  - Acceptance criteria: `task check` and `task test:coverage` pass with required thresholds.

### Phase 2: Runtime Execution and Session Engine (depends on: Phase 1)
#### Subphase 2.1: Execution engine and session lifecycle (depends on: Phase 1)
- Task 2.1.1: Implement runtime traversal across cards with session variable propagation.
  - Dependencies: Phase 1
  - Acceptance criteria: Runtime transitions between cards and preserves session state across steps.
- Task 2.1.2: Implement manifest loading (`deck.hd.yaml`) including entry card and persistence policy.
  - Dependencies: Task 2.1.1
  - Acceptance criteria: Runtime starts from manifest entry and applies policy defaults.
- Task 2.1.3: Implement session persistence strategies (in-memory, sidecar, write-back policy hooks as configured).
  - Dependencies: Task 2.1.2
  - Acceptance criteria: Policy is selected per-deck; session can resume when persistence mode supports it.
- Task 2.1.4: Subphase 2.1 testing gate.
  - Dependencies: Tasks 2.1.1-2.1.3
  - Acceptance criteria: Integration tests covering navigation/state/persistence pass.

#### Subphase 2.2: CLI interaction model (depends on: Subphase 2.1)
- Task 2.2.1: Implement interactive prompts for unresolved input cells.
  - Dependencies: Subphase 2.1
  - Acceptance criteria: CLI asks only for missing required variables and validates input.
- Task 2.2.2: Implement non-interactive `--vars` ingestion with precedence over prompts.
  - Dependencies: Task 2.2.1
  - Acceptance criteria: Batch execution runs without prompts when values are provided.
- Task 2.2.3: Add CLI diagnostics and actionable failure output.
  - Dependencies: Task 2.2.1
  - Acceptance criteria: Errors include card ref and next action guidance.
- Task 2.2.4: Subphase 2.2 testing gate.
  - Dependencies: Tasks 2.2.1-2.2.3
  - Acceptance criteria: CLI snapshot and behavior tests pass for both modes.

#### Subphase 2.3: Rich UX and markdown rendering (depends on: Subphase 2.2)
- Task 2.3.1: Implement Rich-based markdown rendering for card content, prompts, and output summaries.
  - Dependencies: Subphase 2.2
  - Acceptance criteria: Card markdown and runtime status render consistently in terminal output.
- Task 2.3.2: Implement Rich panels/tables for extraction and error diagnostics.
  - Dependencies: Task 2.3.1
  - Acceptance criteria: Errors and extraction outcomes are readable and actionable in structured terminal views.
- Task 2.3.3: Subphase 2.3 testing gate.
  - Dependencies: Tasks 2.3.1-2.3.2
  - Acceptance criteria: Rich rendering and CLI output snapshot tests pass.

#### Phase 2 completion testing gate
- Task 2.P.1: Execute Phase 2 full test suite.
  - Dependencies: Subphases 2.1, 2.2, and 2.3
  - Acceptance criteria: Integration and CLI suites pass; no regressions from Phase 1.

### Phase 3: ACP Integration and Prompt Pipeline (depends on: Phase 2)
#### Subphase 3.1: ACP adapter and provider interface (depends on: Phase 2)
- Task 3.1.1: Implement ACP client abstraction and SDK-backed adapter.
  - Dependencies: Phase 2
  - Acceptance criteria: Runtime can submit rendered prompt and receive response through ACP SDK.
- Task 3.1.2: Implement HTTP/SSE fallback adapter for ACP-compatible endpoints.
  - Dependencies: Task 3.1.1
  - Acceptance criteria: Adapter fallback works when SDK is unavailable.
- Task 3.1.3: Add retry/timeouts and transport-level error mapping.
  - Dependencies: Task 3.1.1
  - Acceptance criteria: Failures map to canonical error context contract.
- Task 3.1.3a: Implement URI trust policy and fetch guards (`https` default, `http` opt-in, domain allowlist hooks, timeout/size/retry limits).
  - Dependencies: Task 3.1.3
  - Acceptance criteria: Remote card fetches fail safely and emit policy-specific diagnostics.
- Task 3.1.4: Subphase 3.1 testing gate.
  - Dependencies: Tasks 3.1.1-3.1.3 and Task 3.1.3a
  - Acceptance criteria: Mocked ACP integration tests pass for success/failure/timeout paths.

#### Subphase 3.2: Prompt rendering and response capture (depends on: Subphase 3.1)
- Task 3.2.1: Implement prompt template renderer with variable interpolation and validation.
  - Dependencies: Subphase 3.1
  - Acceptance criteria: Missing required vars produce typed validation errors.
- Task 3.2.2: Implement automatic Layer 1 instruction synthesis based on output cells.
  - Dependencies: Task 3.2.1
  - Acceptance criteria: Runtime appends named fenced block instruction contract consistently.
- Task 3.2.3: Capture raw ACP response into session for downstream extraction and debugging.
  - Dependencies: Task 3.2.1
  - Acceptance criteria: Raw response is available to extraction cards and logs.
- Task 3.2.4: Subphase 3.2 testing gate.
  - Dependencies: Tasks 3.2.1-3.2.3
  - Acceptance criteria: Prompt contract tests and response-capture tests pass.

#### Phase 3 completion testing gate
- Task 3.P.1: Execute full Phase 3 validation suite.
  - Dependencies: Subphases 3.1 and 3.2
  - Acceptance criteria: All unit and integration tests pass with required coverage.

### Phase 4: Extraction System and Error Cards (depends on: Phase 3)
#### Subphase 4.1: Layered extraction engine (depends on: Phase 3)
- Task 4.1.1: Implement Layer 1 named fenced block extraction.
  - Dependencies: Phase 3
  - Acceptance criteria: Matching fence names populate output variables deterministically.
- Task 4.1.2: Implement `extract` template parser and strategy plugins (anchor, regex, JSONPath/JMESPath, expression).
  - Dependencies: Task 4.1.1
  - Acceptance criteria: Variables can be extracted via configured strategy per target.
- Task 4.1.2a: Implement sandboxed expression extraction policy (default-disabled `expr`, constrained runtime, explicit enablement).
  - Dependencies: Task 4.1.2
  - Acceptance criteria: `expr` cannot access filesystem/network/process APIs and is bounded by runtime limits.
- Task 4.1.3: Implement extraction precedence and fallback behavior.
  - Dependencies: Tasks 4.1.1-4.1.2 and Task 4.1.2a
  - Acceptance criteria: Runtime attempts Layer 1 before template/plugin extraction.
- Task 4.1.4: Subphase 4.1 testing gate.
  - Dependencies: Tasks 4.1.1-4.1.3
  - Acceptance criteria: Extensive extraction edge-case tests pass (partial matches, malformed output, ambiguity).

#### Subphase 4.2: Error routing cards and recovery flows (depends on: Subphase 4.1)
- Task 4.2.1: Implement default and per-card `on_error` routing to error cards.
  - Dependencies: Subphase 4.1
  - Acceptance criteria: Runtime routes failures to configured error cards.
- Task 4.2.2: Inject `_error.*` variables plus partial session state into error card context.
  - Dependencies: Task 4.2.1
  - Acceptance criteria: Error cards can inspect and decide recovery actions.
- Task 4.2.3: Implement recovery actions (halt, retry current card, branch to alternate card).
  - Dependencies: Tasks 4.2.1-4.2.2
  - Acceptance criteria: Recovery behavior is deterministic and logged.
- Task 4.2.3a: Implement retry/hop caps and cycle detection for error routing.
  - Dependencies: Task 4.2.3
  - Acceptance criteria: Recovery aborts deterministically at configured limits and reports precise failure cause.
- Task 4.2.4: Subphase 4.2 testing gate.
  - Dependencies: Tasks 4.2.1-4.2.3 and Task 4.2.3a
  - Acceptance criteria: Error-handling integration tests pass across transport, parsing, extraction, and URI failures.

#### Phase 4 completion testing gate
- Task 4.P.1: Execute full Phase 4 validation suite.
  - Dependencies: Subphases 4.1 and 4.2
  - Acceptance criteria: End-to-end happy path and failure path suites pass.

### Phase 5: Hardening, E2E, and Developer Experience (depends on: Phase 4)
#### Subphase 5.1: E2E workflow suites and fixtures (depends on: Phase 4)
- Task 5.1.1: Build fixture decks for local multi-file stacks and remote URI stacks.
  - Dependencies: Phase 4
  - Acceptance criteria: Fixture decks cover prompt+extract+error-card flows.
- Task 5.1.2: Add E2E runs against local ACP-compatible agent environment.
  - Dependencies: Task 5.1.1
  - Acceptance criteria: Real transport E2E tests pass consistently.
- Task 5.1.3: Add fuzzing for parser/extractor input points (minimum required coverage of fuzz cases).
  - Dependencies: Tasks 5.1.1-5.1.2
  - Acceptance criteria: Fuzz suite detects no crashes/hangs for malformed inputs.
- Task 5.1.4: Subphase 5.1 testing gate.
  - Dependencies: Tasks 5.1.1-5.1.3
  - Acceptance criteria: E2E and fuzz suites pass in CI profile.

#### Subphase 5.2: Documentation and release readiness (depends on: Subphase 5.1)
- Task 5.2.1: Write user docs for card syntax, manifests, URI linking, prompt/extract templates, and error cards.
  - Dependencies: Subphase 5.1
  - Acceptance criteria: Docs include runnable examples and troubleshooting.
- Task 5.2.2: Write contributor docs for architecture, interfaces, and task-based workflows.
  - Dependencies: Task 5.2.1
  - Acceptance criteria: Contributor onboarding can execute local checks from docs.
- Task 5.2.3: Define GitHub release process and baseline changelog/versioning policy.
  - Dependencies: Task 5.2.2
  - Acceptance criteria: Release checklist is documented and repeatable.
- Task 5.2.4: Subphase 5.2 testing gate.
  - Dependencies: Tasks 5.2.1-5.2.3
  - Acceptance criteria: Documentation examples validate in CI or scripted verification.

#### Phase 5 completion testing gate
- Task 5.P.1: Execute project-wide final validation.
  - Dependencies: Subphases 5.1 and 5.2
  - Acceptance criteria: `task check`, `task test:coverage`, integration suite, and E2E suite all pass.

## Parallel Work Design
Parallel lanes that SHOULD be executed by multiple agents after Phase 1 contracts stabilize:
- Lane A: Parser/resolver enhancements and URI cache behavior.
- Lane B: ACP adapter and transport reliability.
- Lane C: Extraction strategies and plugin framework.
- Lane D: CLI UX and interactive/non-interactive flows.
- Lane E: Error cards, diagnostics, and recovery behaviors.
- Lane F: Test fixtures, fuzzing, and E2E harnesses.

Coordination rules:
- Shared interfaces MUST be merged first from Phase 1 and versioned when changed.
- Cross-lane breaking interface changes MUST NOT be introduced without explicit migration notes.

## Testing Strategy
- The project MUST include unit, integration, and E2E tests.
- Unit tests MUST cover parser, navigation resolution, template rendering, extraction strategies, and error routing.
- Integration tests MUST use mocked ACP for deterministic protocol-level behavior.
- E2E tests MUST run against a local ACP-compatible agent.
- Coverage MUST be `>=85%` overall and `>=85%` per module.
- Fuzzing MUST include `>=50` cases per parser/extractor input point.
- Testing gates MUST be passed at end of every subphase and phase before advancing.
- Every subphase and phase testing gate MUST execute integration tests and E2E tests (or explicitly fail if required E2E environment prerequisites are not available).
- A phase or subphase testing gate MUST run, at minimum: `task lint`, `task test`, `task test:coverage`, and `task check`.

## Deployment
- Initial deployment target is GitHub-only distribution.
- The repository MUST document cloning, setup, and run instructions.
- Packaging to PyPI or standalone binaries is out of MVP scope and MAY be added in a post-MVP phase.

## Optional Post-MVP Track: Textual TUI
- A Textual-based TUI MAY be implemented after Phase 5 without changing core parser/executor/extractor contracts.
- The Textual layer SHOULD reuse the same session engine and execution engine used by CLI mode.
- The Textual layer MUST NOT introduce protocol differences in card syntax, extraction behavior, or ACP interaction.

## User Command After Spec
Type `implement SPECIFICATION.md` to start implementation.
