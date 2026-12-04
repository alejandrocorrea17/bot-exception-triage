# Repeated timeouts across robots

- **Category:** timeout
- **Recommended action:** check_system_status

## Symptom
Timeouts on the same application from several robots or processes within a short window. Retries also time out.

## Probable cause
The target system is degraded: database locks, a batch job running in business hours, an overloaded application server. It is not fully down, so errors look like timeouts instead of 5xx or connection refused.

## Steps
1. Count timeouts per application in the last 30 minutes. More than one robot affected points to the system, not the workflow.
2. Check the application status page or monitoring, and ask the application support team.
3. Pause the affected queues to avoid piling up failed items.
4. Resume and reprocess once the system is healthy.

## Recommended action
`check_system_status`. Blind retries add load to a system that is already struggling.
