# Password expired for a service account

- **Category:** credentials
- **Recommended action:** reset_credentials

## Symptom
Login fails with "password expired", "change password at next logon", or the application shows a password change screen that the workflow does not expect.

## Probable cause
The robot's service account follows the same password policy as human users and the password reached its maximum age.

## Steps
1. Confirm the expiry in the identity system (Active Directory, SAP SU01, application admin console).
2. Reset the password following the organization's procedure for service accounts.
3. Update the Credential asset in Orchestrator (or the external vault) with the new value.
4. Re-run one transaction to confirm the login works.
5. Ask whether the account can be exempted from expiry or put on a rotation schedule that updates the vault automatically.

## Recommended action
`reset_credentials`. Retrying will not help and may lock the account.
