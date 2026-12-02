"""Run a session's required checks for one check-in (ATT-26).

The server runs every check itself; the client never reports which checks
passed. Each check kind has a verifier registered in VERIFIERS. A session that
requires a check with no verifier refuses check-ins rather than letting
students skip it. Face (ATT-25) is registered below; QR and GPS plug in here
as they are built.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from sqlalchemy.orm import Session

from app.models.class_session import ClassSession
from app.models.enums import AttendanceStatus, CheckKind
from app.models.student_face_embedding import StudentFaceEmbedding
from app.models.user import User
from app.services.face_embedding import MODEL

REASON_MAX_LENGTH = 200  # attendance_records.reason is VARCHAR(200)


@dataclass(frozen=True)
class CheckResult:
    status: AttendanceStatus  # PRESENT when the check passed
    reason: str | None = None


@dataclass(frozen=True)
class CheckEvidence:
    """What the student sent, already processed by the endpoint. Never stored."""

    face_embedding: list[float] | None = None
    face_threshold: float = 0.30


Verifier = Callable[[Session, User, ClassSession, CheckEvidence], CheckResult]


def cosine_distance(a: list[float], b: list[float]) -> float:
    a_vec, b_vec = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    norms = np.linalg.norm(a_vec) * np.linalg.norm(b_vec)
    if norms == 0:
        return 1.0
    return float(1 - np.dot(a_vec, b_vec) / norms)


def verify_face(
    db: Session, student: User, _session: ClassSession, evidence: CheckEvidence
) -> CheckResult:
    """Compare the photo with this student's own enrolled face, never anyone else's.

    A photo that doesn't match is flagged for the professor to review rather
    than failed, and the student can retry (ATT-25).
    """
    if evidence.face_embedding is None:
        return CheckResult(AttendanceStatus.FAILED, "No face photo was sent")
    enrolled = db.get(StudentFaceEmbedding, student.id)
    if enrolled is None:
        return CheckResult(AttendanceStatus.FAILED, "No enrolled face profile")
    if enrolled.model_name != MODEL:
        return CheckResult(AttendanceStatus.FAILED, "Face profile needs to be enrolled again")
    if cosine_distance(enrolled.embedding, evidence.face_embedding) <= evidence.face_threshold:
        return CheckResult(AttendanceStatus.PRESENT)
    return CheckResult(AttendanceStatus.FLAGGED, "Face did not match the enrolled profile")


VERIFIERS: dict[CheckKind, Verifier] = {CheckKind.FACE: verify_face}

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


def run_checks(
    db: Session, student: User, class_session: ClassSession, evidence: CheckEvidence
) -> CheckResult:
    """Run every required check and combine them. Raises ChecksUnavailable before running any."""
    kinds = required_kinds(class_session)
    missing = [kind for kind in kinds if kind not in VERIFIERS]
    if missing:
        raise ChecksUnavailable(missing)

    results = [VERIFIERS[kind](db, student, class_session, evidence) for kind in kinds]
    status = max((result.status for result in results), key=SEVERITY.__getitem__,
                 default=AttendanceStatus.PRESENT)
    if status == AttendanceStatus.PRESENT:
        return CheckResult(AttendanceStatus.PRESENT)

    reasons = [result.reason or "Check did not pass" for result in results
               if result.status != AttendanceStatus.PRESENT]
    return CheckResult(status, "; ".join(reasons)[:REASON_MAX_LENGTH])
