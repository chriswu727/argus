from __future__ import annotations

from pydantic import StrictInt

from argus.domain.contracts import ErrorCode, Rejection, ToolText
from argus.security import _redact

from .context import current_runtime
from .session import _require_session


def _label(value: str, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit or not value.isprintable():
        return ""
    return _redact(value.strip())[:limit]


def suite_summary(suite: dict) -> str:
    return (
        f"{suite['status']} · {suite['passed']} passed, {suite['failed']} failed, "
        f"{suite['errors']} errors, {suite['skipped']} skipped"
    )


async def record_test_suite(
    name: str,
    passed: StrictInt = 0,
    failed: StrictInt = 0,
    errors: StrictInt = 0,
    skipped: StrictInt = 0,
    failures: list[str] | None = None,
    status: str = "completed",
) -> str:
    """Record totals from an actual project test run in a Web or Computer Use session.

    Host-reported only. Argus runs no command. Use a stable suite name and replace
    totals on update. Status: running, completed, blocked or interrupted. Include
    up to 10 failing test names only. Omit logs, commands, secrets and test data.
    """
    s = _require_session()
    if current_runtime().live is None:
        return Rejection("record_test_suite requires Argus Live.", ErrorCode.PERMISSION)
    if s.mode not in {"web", "computer_use"}:
        return Rejection("record_test_suite requires a Web or Computer Use session.")
    name = _label(name, 120)
    if not name:
        return Rejection("Supply a one-line suite name of 1–120 characters.")
    if status not in ("running", "completed", "blocked", "interrupted"):
        return Rejection("Use status running, completed, blocked or interrupted.")
    counts = (passed, failed, errors, skipped)
    if not all(type(v) is int and 0 <= v <= 1_000_000 for v in counts):
        return Rejection("Test counts must be integers between 0 and 1,000,000.")
    if status == "completed" and not any(counts):
        return Rejection("A completed suite needs test counts. Use blocked if no tests ran.")
    if failures is None:
        failures = []
    if not isinstance(failures, list) or len(failures) > min(10, failed + errors):
        return Rejection("List up to 10 test names, no more than failed plus errors.")
    labels = [_label(value, 200) for value in failures]
    if not all(labels):
        return Rejection("Use one-line failing test names of 1–200 characters each.")
    suite = {
        "name": name,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "failures": labels,
        "status": status,
        "source": "host_reported",
    }
    previous = next((i for i, item in enumerate(s.test_suites) if item["name"] == name), None)
    changed = previous is None or s.test_suites[previous] != suite
    if previous is None:
        if len(s.test_suites) >= 32:
            return Rejection(
                "This session has reached the 32-suite limit. Update an existing name."
            )
        s.test_suites.append(suite)
    elif changed:
        s.test_suites[previous] = suite
    return ToolText(
        f"Host-reported suite {name}: {suite_summary(suite)}",
        {"test_suite": suite, "changed": changed},
    )
