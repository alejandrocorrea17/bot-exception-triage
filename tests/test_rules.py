import pytest

from app.rules import guess_category


# parametrize runs the same test once per (message, expected) pair
@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Could not find the UI element for selector <webctrl id='login' />", "selector"),
        ("Operation timed out after 30000 ms", "timeout"),
        ("TIMEOUT WAITING FOR APP", "timeout"),
        ("Login failed: password expired for user svc_bot", "credentials"),
        ("Invalid credentials for SAP login", "credentials"),
        ("Invoice is missing mandatory field TaxId", "business_data"),
        ("SAP returned 503 Service Unavailable", "system_down"),
        ("Could not start executor: a specified logon session does not exist", "robot_infrastructure"),
        ("Robot went offline, disconnected from Orchestrator", "robot_infrastructure"),
        ("System.OutOfMemoryException was thrown by the job", "robot_infrastructure"),
        ("Low disk space on C: drive of the robot VM", "robot_infrastructure"),
        ("Something weird happened", "unknown"),
        ("Robot BOT_401 finished processing invoice INV-2207", "unknown"),
    ],
)
def test_guess_category(message: str, expected: str) -> None:
    assert guess_category(message) == expected