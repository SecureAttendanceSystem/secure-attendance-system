from datetime import datetime, timezone
from uuid import uuid4

import httpx

from app.models.class_session import ClassSession
from app.models.enums import SessionStatus
from app.services.realtime import SESSION_ENDED, publish_session_event


class FakeResponse:
    def __init__(self, status_code=202):
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "https://test")
            raise httpx.HTTPStatusError(
                "failed", request=request, response=httpx.Response(self.status_code)
            )


def ended_session():
    now = datetime.now(timezone.utc)
    return ClassSession(
        id=uuid4(),
        course_id=uuid4(),
        status=SessionStatus.ENDED,
        actual_start=now,
        actual_end=now,
    )


def test_broadcasts_on_the_courses_private_channel(monkeypatch, settings):
    calls = []
    monkeypatch.setattr(
        "app.services.realtime.httpx.post",
        lambda url, **kwargs: calls.append((url, kwargs)) or FakeResponse(),
    )
    class_session = ended_session()

    publish_session_event(settings, class_session, SESSION_ENDED)

    [(url, kwargs)] = calls
    assert url == "https://test-dummy.supabase.co/realtime/v1/api/broadcast"
    assert kwargs["headers"]["apikey"] == "test-dummy-service-role-key"
    [message] = kwargs["json"]["messages"]
    assert message["topic"] == f"course:{class_session.course_id}"
    assert message["event"] == "session_ended"
    assert message["private"] is True
    # Only session facts; nothing about students.
    assert set(message["payload"]) == {
        "session_id",
        "course_id",
        "status",
        "actual_start",
        "actual_end",
    }
    assert message["payload"]["status"] == "ended"


def test_a_failed_broadcast_is_logged_not_raised(monkeypatch, settings, caplog):
    monkeypatch.setattr(
        "app.services.realtime.httpx.post", lambda *_args, **_kwargs: FakeResponse(500)
    )

    publish_session_event(settings, ended_session(), SESSION_ENDED)

    assert "Could not broadcast session_ended" in caplog.text


def test_an_unreachable_supabase_is_logged_not_raised(monkeypatch, settings, caplog):
    def refuse(*_args, **_kwargs):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr("app.services.realtime.httpx.post", refuse)

    publish_session_event(settings, ended_session(), SESSION_ENDED)

    assert "Could not broadcast session_ended" in caplog.text
