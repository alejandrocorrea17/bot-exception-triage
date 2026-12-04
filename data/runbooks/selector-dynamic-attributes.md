# Selector breaks on dynamic attributes

- **Category:** selector
- **Recommended action:** fix_selector

## Symptom
`SelectorNotFoundException` on a screen that has not changed visually. The failure is intermittent: the same activity works on some transactions and fails on others.

## Probable cause
The selector depends on an attribute generated at runtime, such as an auto-incremented `id`, a session token in `aaname`, a window title with a document number, or an `idx` that shifts when rows are added.

## Steps
1. Open the failing selector in UI Explorer and compare it against the live element for two different transactions.
2. Identify the attribute that changes between runs.
3. Replace it with a stable attribute (`name`, `aaname` without the variable part, a nearby anchor) or with a wildcard (`*`) on the variable segment.
4. Avoid `idx` unless the position is guaranteed by the application.
5. Re-run the transaction set that failed and at least one that succeeded before.

## Recommended action
`fix_selector`. Retrying will not help: the selector will keep failing for the same kind of transactions.
