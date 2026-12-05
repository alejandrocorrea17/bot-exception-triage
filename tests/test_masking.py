import pytest

from app.masking import mask


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Login failed for juan.perez@contoso.com", "Login failed for <EMAIL>"),
        (
            r"File not found: C:\Users\jperez\Documents\input.xlsx",
            r"File not found: C:\Users\<USER>\Documents\input.xlsx",
        ),
        ("Cannot open /home/svc_bot/out/report.csv", "Cannot open /home/<USER>/out/report.csv"),
        ("Payment rejected for account 0012345678", "Payment rejected for account <ACCOUNT_ID>"),
        ("Card 4111 1111 1111 1111 declined", "Card <ACCOUNT_ID> declined"),
        ("Invalid IBAN ES9121000418450200051332", "Invalid IBAN <ACCOUNT_ID>"),
    ],
)
def test_masks_sensitive_values(text, expected):
    assert mask(text).text == expected


@pytest.mark.parametrize(
    "text",
    [
        "Operation timed out after 30000 ms",
        "SAP returned 503 Service Unavailable",
        "Robot BOT_401 finished processing invoice INV-2207",
        "Type Into 'txtVendorName' (Activity id 1.24) at VendorForm.xaml",
        "Job started at 2026-10-06 10:00:00",
        "Queue item 1234567 failed",  # 7 digits: below the account threshold
    ],
)
def test_keeps_operational_details(text):
    result = mask(text)
    assert result.text == text
    assert result.counts == {}


def test_counts_each_kind():
    result = mask("a@b.com and c@d.org, account 12345678")
    assert result.counts == {"email": 2, "account_id": 1}
