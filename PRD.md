# Product Requirements Document: Hyperdown

**Generated**: 2026-03-07
**Status**: Interview complete; specification drafted
**Specification Output**: /Users/visionik/Projects/hyperdown/spec-1/SPECIFICATION.md

## Initial Input

**Project Description**: Implementing a Hypercard inspired form/programming system using markdown, smartdown cells https://smartdown.site/#gallery/Cells.md, concepts from or like smartdown multicards, https://smartdown.site/#gallery/Multicards.md

**I want to build Hyperdown that has the following features:**
1. the primary application is to 1. gather up information from hyperdown templates which are put into a template-prompt to submit to an LLM/coding agent, and 2. sed/regex/or something similar text our of responses from LLM/coding agent to populate hyperdown templates
---

# Specification Generation

Agent workflow for creating project specifications via structured interview.

Legend (from RFC2119): !=MUST, ~=SHOULD, ≉=SHOULD NOT, ⊗=MUST NOT, ?=MAY.

## Input Template

```
I want to build Hyperdown that has the following features:
1. [feature]
2. [feature]
...
N. [feature]
```

## Interview Process

- ~ Use Claude AskInterviewQuestion when available (emulate it if not available)
- ! If Input Template fields are empty: ask overview, then features, then details
- ! Ask **ONE** focused, non-trivial question per step
- ⊗ ask more than one question per step; or try to sneak-in "also" questions
- ~ Provide numbered answer options when appropriate
- ! Include "other" option for custom/unknown responses
- ! make it clear which option you feel is RECOMMENDED
- ! when you are done, append to the end of this file all questions asked and answers given.

**Question Areas:**

- ! Missing decisions (language, framework, deployment)
- ! Edge cases (errors, boundaries, failure modes)
- ! Implementation details (architecture, patterns, libraries)
- ! Requirements (performance, security, scalability)
- ! UX/constraints (users, timeline, compatibility)
- ! Tradeoffs (simplicity vs features, speed vs safety)

**Completion:**

- ! Continue until little ambiguity remains
- ! Ensure spec is comprehensive enough to implement

## Output Generation

- ! Generate as /Users/visionik/Projects/hyperdown/spec-1/SPECIFICATION.md
- ! follow all relevant deft guidelines
- ! use RFC2119 MUST, SHOULD, MAY, SHOULD NOT, MUST NOT wording
- ! Break into phases, subphases, tasks
- ! end of each phase/subphase must implement and run testing until it passes
- ! Mark all dependencies explicitly: "Phase 2 (depends on: Phase 1)"
- ! Design for parallel work (multiple agents)
- ⊗ Write code (specification only)

## Afterwards

- ! let user know to type "implement SPECIFICATION.md" to start implementation

**Structure:**

```markdown
# Project Name

## Overview

## Requirements

## Architecture

## Implementation Plan

### Phase 1: Foundation

#### Subphase 1.1: Setup

- Task 1.1.1: (description, dependencies, acceptance criteria)

#### Subphase 1.2: Core (depends on: 1.1)

### Phase 2: Features (depends on: Phase 1)

## Testing Strategy

## Deployment
```

## Best Practices

- ! Detailed enough to implement without guesswork
- ! Clear scope boundaries (in vs out)
- ! Include rationale for major decisions
- ~ Size tasks for 1-4 hours
- ! Minimize inter-task dependencies
- ! Define clear component interfaces

## Anti-Patterns

- ⊗ Multiple questions at once
- ⊗ Assumptions without clarifying
- ⊗ Vague requirements
- ⊗ Missing dependencies
- ⊗ Sequential tasks that could be parallel
---

## Interview Log: Questions Asked and Answers Given

1) Question: What is the primary runtime/interface for Hyperdown?
- Answer: CLI tool using ACP (Agent Client Protocol) to interact with LLMs.

2) Question: What implementation language/runtime should be used?
- Answer: Python, with Rich for core CLI rendering and Textual as an optional later TUI layer.

3) Question: How should template cells be declared?
- Answer: Smartdown-style cells (Markdown link syntax).

4) Question: How should prompt templates be defined?
- Answer: Combined approach of card navigation plus co-located prompt blocks (Option 1 + Option 3 conceptually).

5) Question: Should card navigation support cards across multiple files?
- Answer: Yes.

6) Question: Should cross-card navigation support URIs (`file://`, `http://`, `https://`)?
- Answer: Yes; use URI-based card references.

7) Question: How should LLM response extraction work?
- Answer: Layer 1 (named fenced blocks) is required.
- Additional clarification: extraction MUST also support a template-driven extraction format for flexible parsing of non-conforming output.
- Additional clarification: extraction templates SHOULD support regex and potentially more powerful strategies.

8) Question: Should extraction be represented as first-class cards?
- Answer: Yes; extraction card can be first card in the LLM→ACP→Hyperdown return stack.

9) Question: Clarified directional flow for response path?
- Answer: LLM → ACP → Hyperdown: extraction card.

10) Question: How should ACP integration be implemented initially?
- Answer: Use the official ACP Python SDK when available, with HTTP/SSE fallback as needed.

11) Question: CLI interaction model?
- Answer: Both interactive default and non-interactive `--vars` mode.

12) Question: Session state persistence policy?
- Answer: Configurable per deck via manifest.

13) Question: Distribution strategy for initial release?
- Answer: GitHub only for now.

14) Question: Error handling strategy?
- Answer: Use dedicated error handling cards for more specific error flows.

15) Question: Testing strategy?
- Answer: Both unit/integration tests and E2E tests.

