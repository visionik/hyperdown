---
entry: ./cards.hd.md::Collect
persistence_policy: in-memory
retry_limit: 2
error_hop_limit: 5
max_execution_hops: 40
expr_enabled: false
on_error: ./cards.hd.md::Collect
uri_policy:
  allow_http: false
  allowed_domains: []
  request_timeout_seconds: 20
  max_response_bytes: 1000000
  max_fetch_retries: 2
---
# Card: Bootstrap
[Start](./cards.hd.md::Collect)
