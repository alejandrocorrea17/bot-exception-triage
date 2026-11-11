"""Generate a reproducible synthetic dataset of historical RPA robot exceptions.

Usage:
    uv run python -m scripts.generate_dataset [--count 200] [--seed 42] [--output PATH]

Every record carries the ground-truth category and the action that resolved it.
The messages come from fixed templates, so this data is for RAG ingestion and
smoke tests only. The evaluation set (data/eval_cases.jsonl) must use different
wording and is reviewed by a human.
"""

import argparse
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_OUTPUT = Path("data/historical_exceptions.jsonl")

# One resolution action per category: in the historical data the category decides the fix
CATEGORY_ACTIONS: dict[str, str] = {
    "selector": "fix_selector",
    "timeout": "retry",
    "credentials": "reset_credentials",
    "business_data": "escalate_to_business",
    "system_down": "check_system_status",
    "robot_infrastructure": "restart_session",
}

ROBOTS_BY_PROCESS: dict[str, list[str]] = {
    "InvoiceProcessing": ["BOT_INVOICES_01", "BOT_INVOICES_02"],
    "VendorOnboarding": ["BOT_VENDORS_01"],
    "PayrollReconciliation": ["BOT_PAYROLL_01", "BOT_PAYROLL_02"],
    "ClaimsIntake": ["BOT_CLAIMS_01"],
    "OrderToCash": ["BOT_O2C_01", "BOT_O2C_02"],
    "BankStatementUpload": ["BOT_TREASURY_01"],
}

APPS = ["SAP GUI", "SAP Fiori", "Salesforce", "Oracle EBS", "Workday", "Vendor Portal", "ServiceNow"]
SCREENS = ["login page", "invoice entry screen", "search results grid", "approval dialog", "vendor master form"]
SELECTORS = [
    "<webctrl id='btnSubmit' tag='BUTTON' />",
    "<wnd app='saplogon.exe' cls='SAP_FRONTEND_SESSION' /><ctrl name='Document Number' />",
    "<webctrl aaname='Save' tag='INPUT' type='submit' />",
    "<html app='msedge.exe' title='Vendor Portal*' /><webctrl idx='3' tag='TABLE' />",
    "<wnd app='excel.exe' /><ctrl role='cell' name='B2' />",
]
ACTIVITIES = ["Click", "Type Into", "Get Text", "Element Exists", "Select Item"]
TIMEOUTS_MS = [30000, 45000, 60000, 90000, 120000]
SERVICE_USERS = ["svc_rpa_sap", "svc_rpa_sf", "svc_bot_finance", "svc_rpa_portal"]
FIELDS = ["TaxId", "PO Number", "Cost Center", "IBAN", "Due Date", "Vendor Code"]
HTTP_DOWN = ["502 Bad Gateway", "503 Service Unavailable", "504 Gateway Timeout"]
HOSTS = ["sap-prd-app01", "api.vendorportal.example.com", "oracle-ebs-prd", "sftp.bank.example.com"]
MACHINES = ["VM-RPA-PRD-03", "VM-RPA-PRD-07", "VM-RPA-PRD-11"]

TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "selector": [
        ("UiPath.Core.SelectorNotFoundException",
         "{activity}: Could not find the user-interface (UI) element for this action. Selector: {selector}"),
        ("UiPath.Core.SelectorNotFoundException",
         "Cannot find the UI element corresponding to this selector: {selector} on the {screen} of {app}"),
        ("UiPath.Core.ElementOperationException",
         "{activity} failed: the UI element is not visible or is disabled on the {screen} of {app}"),
        ("UiPath.Core.SelectorNotFoundException",
         "Element not found after {app} UI update. Activity '{activity}' targets {selector}"),
    ],
    "timeout": [
        ("System.TimeoutException",
         "{activity} timed out after {ms} ms waiting for the {screen} of {app}"),
        ("UiPath.Core.Activities.TimeoutException",
         "Timeout reached while waiting for {app} to respond ({ms} ms)"),
        ("System.TimeoutException",
         "The operation has timed out. {app} took too long to load the {screen}"),
        ("System.Net.Http.HttpRequestException",
         "HTTP request to {host} timed out after {ms} ms"),
    ],
    "credentials": [
        ("System.UnauthorizedAccessException",
         "Login failed for user {user} in {app}: invalid username or password"),
        ("UiPath.Core.Activities.OrchestratorHttpException",
         "Get Credential: asset '{app} - {user}' returned 401 Unauthorized"),
        ("System.Security.Authentication.AuthenticationException",
         "Password expired for service account {user}. {app} requires a password change"),
        ("System.UnauthorizedAccessException",
         "Account locked: too many failed login attempts for {user} on {app}"),
    ],
    "business_data": [
        ("UiPath.Core.BusinessRuleException",
         "Invoice {doc} is missing mandatory field {field}"),
        ("UiPath.Core.BusinessRuleException",
         "Value '{bad_value}' in field {field} is not valid for document {doc}"),
        ("UiPath.Core.BusinessRuleException",
         "Duplicate invoice detected: {doc} was already posted in {app}"),
        ("UiPath.Core.BusinessRuleException",
         "Vendor for document {doc} is blocked for payment in {app}"),
    ],
    "system_down": [
        ("System.Net.WebException",
         "{app} returned {http_down} when calling {host}"),
        ("System.Net.Sockets.SocketException",
         "No connection could be made because the target machine actively refused it ({host}:443)"),
        ("System.Net.WebException",
         "The remote name could not be resolved: '{host}'. {app} is unreachable"),
        ("UiPath.Core.Activities.ApplicationNotRespondingException",
         "{app} is down for unscheduled maintenance; login page shows 'System unavailable'"),
    ],
    "robot_infrastructure": [
        ("UiPath.Robot.ExecutorException",
         "Could not start executor on {machine}. A specified logon session does not exist"),
        ("UiPath.Robot.RobotException",
         "Robot {robot} is disconnected from Orchestrator; heartbeat lost on {machine}"),
        ("System.IO.IOException",
         "There is not enough space on the disk of {machine} to write the temp file"),
        ("System.OutOfMemoryException",
         "Exception of type 'System.OutOfMemoryException' was thrown on {machine} while running {robot}"),
        ("UiPath.Robot.RobotException",
         "The robot could not create an interactive Windows session on {machine}: RDP connection failed"),
    ],
}

SEVERITY_WEIGHTS: dict[str, tuple[int, int, int]] = {
    # (low, medium, high)
    "selector": (2, 6, 2),
    "timeout": (4, 5, 1),
    "credentials": (1, 4, 5),
    "business_data": (5, 4, 1),
    "system_down": (0, 3, 7),
    "robot_infrastructure": (1, 4, 5),
}

START = datetime(2026, 7, 1, tzinfo=timezone(timedelta(hours=-5)))
WINDOW_MINUTES = 90 * 24 * 60


def _category_plan(count: int, rng: random.Random) -> list[str]:
    # Balanced counts (differ by at most one) in shuffled order, so every category is covered
    categories = list(CATEGORY_ACTIONS)
    base, extra = divmod(count, len(categories))
    plan = [c for i, c in enumerate(categories) for _ in range(base + (1 if i < extra else 0))]
    rng.shuffle(plan)
    return plan


def _record(category: str, rng: random.Random) -> dict:
    process = rng.choice(sorted(ROBOTS_BY_PROCESS))
    robot = rng.choice(ROBOTS_BY_PROCESS[process])
    exception_type, template = rng.choice(TEMPLATES[category])
    slots = {
        "activity": rng.choice(ACTIVITIES),
        "selector": rng.choice(SELECTORS),
        "screen": rng.choice(SCREENS),
        "app": rng.choice(APPS),
        "ms": rng.choice(TIMEOUTS_MS),
        "host": rng.choice(HOSTS),
        "user": rng.choice(SERVICE_USERS),
        "field": rng.choice(FIELDS),
        "doc": f"INV-{rng.randint(10000, 99999)}",
        "bad_value": rng.choice(["N/A", "00/00/0000", "-1", "ABC123", ""]),
        "http_down": rng.choice(HTTP_DOWN),
        "machine": rng.choice(MACHINES),
        "robot": robot,
    }
    occurred_at = START + timedelta(minutes=rng.randrange(WINDOW_MINUTES))
    severity = rng.choices(["low", "medium", "high"], weights=SEVERITY_WEIGHTS[category])[0]
    return {
        "robot_name": robot,
        "process_name": process,
        "exception_type": exception_type,
        "message": template.format(**slots),
        "severity": severity,
        "occurred_at": occurred_at.isoformat(),
        "category": category,
        "action": CATEGORY_ACTIONS[category],
    }


def generate(count: int = 200, seed: int = 42) -> list[dict]:
    """Return `count` records; the same (count, seed) always yields the same records."""
    if count < len(CATEGORY_ACTIONS):
        raise ValueError(f"count must be at least {len(CATEGORY_ACTIONS)} to cover every category")
    rng = random.Random(seed)  # local generator: no shared global random state
    plan = _category_plan(count, rng)
    records = [_record(category, rng) for category in plan]
    records.sort(key=lambda r: r["occurred_at"])
    # Ids follow chronological order, which reads naturally in the file and in retrieval results
    return [{"id": f"HIST-{i:04d}", **r} for i, r in enumerate(records, start=1)]


def write_jsonl(records: list[dict], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": identical bytes on Windows and Linux, so the file diff stays clean
    with output.open("w", encoding="utf-8", newline="\n") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    records = generate(args.count, args.seed)
    write_jsonl(records, args.output)

    counts: dict[str, int] = {}
    for record in records:
        counts[record["category"]] = counts.get(record["category"], 0) + 1
    print(f"Wrote {len(records)} records to {args.output} (seed {args.seed})")
    for category, n in sorted(counts.items()):
        print(f"  {category:<22} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
