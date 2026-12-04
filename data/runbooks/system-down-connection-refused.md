# Connection refused or host not reachable

- **Category:** system_down
- **Recommended action:** check_system_status

## Symptom
`SocketException`, "connection refused", "no route to host", "the remote name could not be resolved", or the SAP logon pad cannot reach the server.

## Probable cause
The server is down, the service is not listening, DNS cannot resolve the host, or a firewall or VPN change blocks the robot's network.

## Steps
1. From the robot machine, test name resolution and the port (`Test-NetConnection host -Port 443`).
2. Test the same from another machine. If only the robot fails, it is a network issue on the robot side.
3. Escalate to infrastructure or the application team with the test results.

## Recommended action
`check_system_status`. If only the robot's machine cannot connect, treat it as robot infrastructure instead.
