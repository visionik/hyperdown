---
entry: file://./workflow.hd.md::main
lua_enabled: true
on_error: "::error"
retry_limit: 1
error_hop_limit: 3
---

# Card: main

[topic_field](:?topic)  
[audience_field](:?audience)  
[context_field](:3?context)

[generate](::generate)  
[on_error](::error)

[begin lua card:on_open]
hd.log("opened card: " .. hd.card.name)
if not hd.topic or hd.topic == "" then
  hd.topic = "hyperdown scripting model"
end
[end lua]

[begin lua object:topic_field:on_change]
hd.topic = event.value
hd.log("topic updated: " .. event.value)
[end lua]

[begin lua object:generate:on_click]
if not hd.topic or hd.topic == "" then
  hd.log("topic is required before generating")
  return
end
hd.goto("generate")
[end lua]

# Card: generate

[draft_spec](:!draft_spec)  
[open_questions](:!open_questions)

[continue](::review)  
[on_error](::error)

[begin lua card:on_open]
hd.log("preparing prompt for " .. (hd.topic or "unknown topic"))
[end lua]

[begin prompt]
You are helping draft a product spec.

topic: {{topic}}
audience: {{audience}}
context:
{{context}}

Return exactly two fenced blocks:
```draft_spec
...
```
```open_questions
...
```
[end prompt]

[begin lua object:continue:on_click]
hd.goto("review")
[end lua]

# Card: review

[decision](:?decision)  
[final_spec](:!final_spec)

[approve](::done)  
[revise](::main)  
[on_error](::error)

[begin lua card:on_open]
hd.log("reviewing generated draft")
if hd.draft_spec and hd.draft_spec ~= "" then
  hd.final_spec = hd.draft_spec
end
[end lua]

[begin lua object:approve:on_click]
hd.decision = "approved"
hd.goto("done")
[end lua]

[begin lua object:revise:on_click]
hd.decision = "revise"
hd.goto("main")
[end lua]

# Card: done

[begin lua card:on_open]
hd.log("workflow complete")
[end lua]

# Card: error

[begin lua card:on_open]
hd.log("error in card " .. (hd["_error.card"] or "?") .. ": " .. (hd["_error.message"] or "?"))
[end lua]
