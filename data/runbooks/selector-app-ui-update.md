# Selector fails after a target application update

- **Category:** selector
- **Recommended action:** fix_selector

## Symptom
Many robots that use the same application start failing on the same activity at about the same time, all with `SelectorNotFoundException` or "Could not find the UI element".

## Probable cause
The target application (SAP GUI patch, Salesforce release, web portal redeploy) changed the structure, tags or names of the UI. The selectors captured before the release no longer match.

## Steps
1. Confirm with the application owner or the release calendar whether there was a deployment.
2. Capture the element again with UI Explorer on the new version.
3. Update the selector in the Object Repository so every process that reuses it gets the fix.
4. Publish a new package version and update the affected processes in Orchestrator.
5. Reprocess the queue items that failed during the window.

## Recommended action
`fix_selector`. Group all exceptions from the same release into one incident instead of opening one per robot.
