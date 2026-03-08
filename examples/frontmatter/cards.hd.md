# Card: Collect
[Topic](:?Topic)
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)
[Next](::Clarify)

```prompt
You are a planning assistant.
Respond using ONLY:
Draft: provide a draft.
OpenQuestions: provide open questions.

Topic: {{Topic}}
```

# Card: Clarify
[OpenQuestions](:?OpenQuestions)
[FinalSpec](:!FinalSpec)

```prompt
Resolve these questions: {{OpenQuestions}}
Respond using ONLY:
FinalSpec: provide finalized result.
```
