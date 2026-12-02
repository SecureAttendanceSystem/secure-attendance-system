"""Tell course members about session changes through Supabase Realtime Broadcast.

The backend is the only sender: it posts with the service role key after the
change is committed. Students and professors listen on the private channel
``course:{course_id}``; the policy on realtime.messages (see the
``realtime_course_channels`` migration) lets only that course's members join.
Events carry no personal data, only enough for the page to refetch from the API.
"""

import logging

import httpx

from app.core.config import Settings
from app.models.class_session import ClassSession

logger = logging.getLogger(__name__)

SESSION_STARTED = "session_started"
SESSION_ENDED = "session_ended"


def course_topic(course_id) -> str:
    return f"course:{course_id}"


def _iso(value):
    return value.isoformat() if value is not None else None


def publish_session_event(settings: Settings, class_session: ClassSession, event: str) -> None:
    """Send one broadcast. A failure is logged, never raised: the change is already saved."""
    service_key = settings.supabase_service_role_key.get_secret_value()
    message = {
        "topic": course_topic(class_session.course_id),
        "event": event,
        "private": True,
        "payload": {
            "session_id": str(class_session.id),
            "course_id": str(class_session.course_id),
            "status": class_session.status.value,
            "actual_start": _iso(class_session.actual_start),
            "actual_end": _iso(class_session.actual_end),
        },
    }
    try:
        response = httpx.post(
            f"{settings.supabase_url}/realtime/v1/api/broadcast",
            headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
            json={"messages": [message]},
            timeout=5,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        logger.warning(
            "Could not broadcast %s for session %s", event, class_session.id, exc_info=True
        )
