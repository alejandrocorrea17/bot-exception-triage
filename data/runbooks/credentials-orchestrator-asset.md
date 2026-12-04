# Credential asset missing or not authorized

- **Category:** credentials
- **Recommended action:** reset_credentials

## Symptom
`Get Credential` or `Get Asset` fails with 401, 403, "asset not found", or returns an empty password.

## Probable cause
The asset does not exist in the folder where the process runs, the robot account lacks permission on it, the per-robot value was never set, or the external vault connection expired.

## Steps
1. Check that the asset name in the workflow matches Orchestrator exactly, including folder.
2. Check whether the asset has a per-robot value and whether this robot has one.
3. Check the robot's role permissions on assets in that folder.
4. If the asset comes from an external vault (CyberArk, Azure Key Vault), check the credential store connection.

## Recommended action
`reset_credentials`. This is a configuration problem in Orchestrator, not in the target application.
