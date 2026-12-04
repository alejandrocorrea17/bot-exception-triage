# Executor cannot start or create a session

- **Category:** robot_infrastructure
- **Recommended action:** restart_session

## Symptom
"Could not start executor", "a specified logon session does not exist", "could not create an interactive session", or RDP connection failures on an unattended robot.

## Probable cause
A stale Windows session on the robot machine, a user logged in interactively on the same account, a pending Windows update reboot, or wrong machine credentials in Orchestrator.

## Steps
1. Check in Orchestrator whether the machine is connected and whether the robot user has an active session.
2. Log off the stale session (`logoff` from an admin session or via the remote management tool).
3. If it fails again, reboot the machine.
4. Verify that the Windows credentials stored for the robot in Orchestrator are current.

## Recommended action
`restart_session`. If restarting does not help, check the robot's Windows credentials, which may have expired like any other password.
