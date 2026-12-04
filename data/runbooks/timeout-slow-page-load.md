# Timeout waiting for a screen to load

- **Category:** timeout
- **Recommended action:** retry

## Symptom
`TimeoutException` or "took too long" while waiting for a page, window or report to appear. It happens occasionally and the next transaction usually succeeds.

## Probable cause
Temporary slowness in the target application or the network: heavy reports, peak-hour load, a slow VPN. The application is up.

## Steps
1. Confirm that other transactions from the same robot in the last hour succeeded.
2. Retry the transaction, ideally after a short wait (one to five minutes).
3. If it is a known heavy screen, compare the configured timeout with the real load time measured in the logs.

## Recommended action
`retry`. If retries keep failing or several robots are affected, follow the runbook for persistent slowness instead.
