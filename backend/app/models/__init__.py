"""Import each model here so Alembic discovers its table metadata.

All models should inherit from app.database.base.Base.
"""

from app.models.attendance import AttendanceRecord
from app.models.audit_log import AuditLog
from app.models.check_in_challenge import CheckInChallenge
from app.models.class_session import ClassSession, SessionRequiredCheck
from app.models.course import Course, CourseInstructor, Enrollment
from app.models.enums import AttendanceStatus, CheckKind, SessionStatus
from app.models.student_face_embedding import StudentFaceEmbedding
from app.models.user import User, UserRole

__all__ = [
    "AttendanceRecord",
    "AttendanceStatus",
    "AuditLog",
    "CheckInChallenge",
    "CheckKind",
    "ClassSession",
    "Course",
    "CourseInstructor",
    "Enrollment",
    "SessionRequiredCheck",
    "SessionStatus",
    "StudentFaceEmbedding",
    "User",
    "UserRole",
]
