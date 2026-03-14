# Card: Collect
[Topic](:?Topic)
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)
[Next](::Extract)
[on_error](::Err)

```prompt
Write about {{Topic}}.
```

# Card: Extract
[Draft](:!Draft)
[OpenQuestions](:!OpenQuestions)

# Card: Err
[Halt](::@halt)
