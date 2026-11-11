# Timeout on an HTTP or API call

- **Category:** timeout
- **Recommended action:** retry

## Symptom
`HttpRequestException` or `TaskCanceledException` with a message such as "request timed out after N ms" when the robot calls a REST API or downloads a file.

## Probable cause
The remote service answered too slowly for the configured timeout. Typical with large payloads, cold-started services, or rate limiting that delays responses.

## Steps
1. Check whether the call is idempotent. If it creates records, verify in the target system that the record was not created before retrying.
2. Retry with exponential backoff (for example 30 s, 2 min, 5 min).
3. If the payload is large, consider pagination or a longer timeout for that endpoint only.

## Recommended action
`retry`, only after confirming the call is safe to repeat. A non-idempotent call that may have succeeded should be checked by a person first.
