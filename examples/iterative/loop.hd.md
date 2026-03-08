---
persistence_policy: in-memory
retry_limit: 2
error_hop_limit: 5
max_execution_hops: 40
expr_enabled: false
uri_policy:
  allow_http: false
  allowed_domains: []
  request_timeout_seconds: 20
  max_response_bytes: 1000000
  max_fetch_retries: 2
---
# Card: Collect
[Topic](:?Topic)
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)
[Next](::ExtractDraft)

```prompt
You are a planning assistant.
Respond using ONLY:
Draft: provide a draft specification.
OpenQuestions: provide open questions.
```

Topic: {{Topic}}
```

# Card: ExtractDraft
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)
[Clarify](::Clarify)

# Card: Clarify
[OpenQuestions](:?OpenQuestions)
[FinalSpec](:!FinalSpec)
[Next](::ExtractFinal)

```prompt
Resolve these questions: {{OpenQuestions}}
Respond using ONLY:
FinalSpec: provide finalized result.
```
```

# Card: ExtractFinal
[FinalSpec](:!FinalSpec)
