---
persistence_policy: in-memory
retry_limit: 2
error_hop_limit: 5
max_execution_hops: 20
expr_enabled: false
uri_policy:
  allow_http: false
  allowed_domains: []
  request_timeout_seconds: 20
  max_response_bytes: 1000000
  max_fetch_retries: 2
---
# Card: Main
[Topic](:?Topic)
[Draft](:!Draft)

```prompt
Write about {{Topic}}.
```
