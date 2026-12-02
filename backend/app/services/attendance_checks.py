"""Run a session's required checks for one check-in (ATT-26).

The server runs every check itself; the client never reports which checks
passed. Each check kind has a verifier registered in VERIFIERS. A session that
requires a check with no verifier refuses check-ins rather than letting
students skip it: face (ATT-25), QR and GPS plug in here as they are built.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.class_session import ClassSession
from app.models.enums import AttendanceStatus, CheckKind
from app.models.user import User

REASON_MAX_LENGTH = 200  # attendance_records.reason is VARCHAR(200)


@dataclass(frozen=True)
class CheckResult:
    status: AttendanceStatus  # PRESENT when the check passed
    reason: str | None = None


Verifier = Callable[[Session, User, ClassSession], CheckResult]

VERIFIERS: dict[CheckKind, Verifier] = {}

# The worst result decides the check-in: one failed check fails it, one flagged check flags it.
SEVERITY = {AttendanceStatus.PRESENT: 0, AttendanceStatus.FLAGGED: 1, AttendanceStatus.FAILED: 2}


class ChecksUnavailable(Exception):
    def __init__(self, kinds: list[CheckKind]):
        self.kinds = kinds
        names = ", ".join(kind.value for kind in kinds)
        super().__init__(f"This session requires checks that aren't available yet: {names}")


def required_kinds(class_session: ClassSession) -> list[CheckKind]:
    kinds = {check.check_kind for check in class_session.required_checks}
    return [kind for kind in CheckKind if kind in kinds]


def run_checks(db: Session, student: User, class_session: ClassSession) -> CheckResult:
    """Run every required check and combine them. Raises ChecksUnavailable before running any."""
    kinds = required_kinds(class_session)
    missing = [kind for kind in kinds if kind not in VERIFIERS]
    if missing:
        raise ChecksUnavailable(missing)

    results = [VERIFIERS[kind](db, student, class_session) for kind in kinds]
    status = max((result.status for result in results), key=SEVERITY.__getitem__,
                 default=AttendanceStatus.PRESENT)
    if status == AttendanceStatus.PRESENT:
        return CheckResult(AttendanceStatus.PRESENT)

    reasons = [result.reason or "Check did not pass" for result in results
               if result.status != AttendanceStatus.PRESENT]
    return CheckResult(status, "; ".join(reasons)[:REASON_MAX_LENGTH])
