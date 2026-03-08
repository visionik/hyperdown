---
persistence_policy: in-memory
retry_limit: 2
error_hop_limit: 5
max_execution_hops: 80
expr_enabled: false
uri_policy:
  allow_http: false
  allowed_domains: []
  request_timeout_seconds: 20
  max_response_bytes: 1000000
  max_fetch_retries: 2
---
# Card: MakeSpec
[ProjectName](:?ProjectName)
[Features](:6?Features)
[Constraints](:4?Constraints)

```prompt
You are running the "Specification Generation" workflow.

Use RFC2119 language (MUST, SHOULD, MAY, SHOULD NOT, MUST NOT) in the generated spec where applicable.

Project name: {{ProjectName}}

Features:
{{Features}}

Constraints:
{{Constraints}}

Workflow requirements:
- Use AskInterviewQuestion behavior (emulate if unavailable).
- If any required details are still missing, ask for overview, then features, then details.
- Ask exactly ONE focused, non-trivial question per step.
- Never ask more than one question per step.
- Provide numbered answer options when appropriate.
- Include an "Other / I don't know yet" option.
- Clearly indicate which option is RECOMMENDED.
- Keep asking questions until there is little ambiguity left.
- Cover missing decisions, edge cases, implementation details, requirements, UX/constraints, and tradeoffs.
- Do not write code.

Output behavior:
- If ambiguity remains: ask the next single interview question.
- If ambiguity is VERY low: produce full SPECIFICATION.md content with this structure:
  - Project Name
  - Overview
  - Requirements
  - Architecture
  - Implementation Plan
    - Phases, subphases, and tasks
    - Explicit dependencies (example: "Phase 2 (depends on: Phase 1)")
    - Parallelizable work where possible
    - End each phase/subphase with implementation + testing until passing
  - Testing Strategy
  - Deployment
- Tasks SHOULD be sized to roughly 1-4 hours.
- Include clear scope boundaries and rationale for major decisions.
- At the very end, include interview log (all questions asked and answers given).
- After the specification, tell the user: type "implement SPECIFICATION.md" to start implementation.
```
