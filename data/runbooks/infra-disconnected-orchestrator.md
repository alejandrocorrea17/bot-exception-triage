# Robot disconnected from Orchestrator

- **Category:** robot_infrastructure
- **Recommended action:** restart_session

## Symptom
The robot shows as disconnected or unresponsive, heartbeats stop, and jobs stay pending or end with "robot is not available".

## Probable cause
The UiPath Robot service stopped, the machine lost network access to Orchestrator, a proxy or certificate change blocks the connection, or the machine is shut down.

## Steps
1. Check that the machine is up and reachable.
2. Restart the UiPath Robot service.
3. Check connectivity from the machine to the Orchestrator URL.
4. If several robots disconnected at the same time, suspect the network or Orchestrator itself and escalate to infrastructure.

## Recommended action
`restart_session` for a single robot. Several robots at once is an infrastructure incident, not a restart.
