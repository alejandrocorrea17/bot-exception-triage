# Input document is missing a mandatory field

- **Category:** business_data
- **Recommended action:** escalate_to_business

## Symptom
`BusinessRuleException` stating that a mandatory field is empty or missing (tax ID, PO number, cost center, due date).

## Probable cause
The input (invoice, form, spreadsheet row) is incomplete. The robot and the systems are working correctly.

## Steps
1. Do not retry: the data will be the same.
2. Send the item to the business owner with the document reference and the missing field.
3. When the business corrects the data, the item can be reprocessed as a new queue item.

## Recommended action
`escalate_to_business`. This should not create an IT incident.
