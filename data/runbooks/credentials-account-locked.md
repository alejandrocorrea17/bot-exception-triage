# Service account locked

- **Category:** credentials
- **Recommended action:** reset_credentials

## Symptom
"Account locked", "too many failed attempts" or "user is disabled" when the robot logs in.

## Probable cause
Repeated failed logins, often from a robot retrying with an outdated password, or from two processes using the same account with different stored passwords.

## Steps
1. Stop the retry loop: pause the process or the queue that keeps trying to log in.
2. Find the source of the failed attempts (which robot, which asset).
3. Unlock the account and reset the password if it was the cause.
4. Make sure every asset that uses the account holds the same, current value.
5. Resume the process.

## Recommended action
`reset_credentials`. Pausing the retries comes first, or the account will lock again.
