# Duplicate document or invalid business value

- **Category:** business_data
- **Recommended action:** escalate_to_business

## Symptom
The target system rejects the transaction with "duplicate", "already posted", "value not valid", "vendor blocked", or a format error in an amount, date or bank account.

## Probable cause
The input breaks a business rule: the invoice was already posted, the vendor is blocked for payment, a date is in the wrong format, or an IBAN fails validation.

## Steps
1. For duplicates, confirm in the target system whether the original posting is correct. Do not post again.
2. For invalid values, record the field, the received value and the rule that rejected it.
3. Send it to the business owner for a decision.

## Recommended action
`escalate_to_business`. A wrong date format coming from a robot's own transformation is a development bug, not a business case: check the input file before escalating.
