# Target application returns 5xx

- **Category:** system_down
- **Recommended action:** check_system_status

## Symptom
HTTP 502, 503 or 504, "Service Unavailable", or a maintenance page instead of the application.

## Probable cause
The application or a component in front of it (load balancer, gateway) is down or in maintenance.

## Steps
1. Check the application status page and the maintenance calendar.
2. If it is unplanned, notify the application support team, or confirm that they already know.
3. Pause the queues that depend on the application.
4. Resume and reprocess when the service is back.

## Recommended action
`check_system_status`. One incident per outage, linked to every affected robot, instead of one per failed transaction.
