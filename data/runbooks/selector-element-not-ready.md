# UI element exists but is not ready

- **Category:** selector
- **Recommended action:** retry

## Symptom
The activity reports that the element is not visible, is disabled, or cannot be interacted with, but a human opening the same screen a few seconds later sees it normally.

## Probable cause
The robot acted before the page finished rendering: a spinner overlay, a lazy-loaded grid, or a button that is enabled only after a background validation. The selector itself is correct.

## Steps
1. Check the screenshot attached to the exception, if any: look for a loading overlay or a greyed-out control.
2. Retry the transaction once.
3. If it happens repeatedly, the fix belongs in the workflow: add a `Check App State` or wait for the element to become enabled instead of a fixed delay.

## Recommended action
`retry` for the current transaction. If the same activity fails this way more than three times in a day, open a development ticket to add an explicit wait. Do not change the selector.
