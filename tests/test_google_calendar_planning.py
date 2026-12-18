from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from backend import graph
from backend.agents import scheduler
from backend.agents.extractor import ExtractionResult
from backend.agents.intent import IntentResult, IntentType
from backend.google_calendar import GoogleCalendarClient, GoogleCalendarError
from backend.google_calendar_preferences import (
    hide_google_event,
    restore_google_event,
    visible_google_events,
)
from backend.models import (
    CalendarEvent,
    EventType,
    Priority,
    RecurringClass,
    Schedule,
    Task,
    UserSettings,
)

NOW = datetime(2026, 1, 5, 8)
END = datetime(2026, 1, 6)
SETTINGS = UserSettings(
    daily_study_minutes=180,
    daily_start_time="08:00",
    daily_end_time="16:00",
    daily_commute_minutes=0,
    daily_rest_minutes=0,
)


def task():
    return Task(
        id="task",
        title="Задача",
        subject="Python",
        deadline=END,
        daily_study_target_minutes=120,
        difficulty=3,
    )


def local_event(event_type, start=NOW, end=NOW + timedelta(hours=1)):
    return CalendarEvent(
        id="local",
        title="Локальный блок",
        type=event_type,
        start=start,
        end=end,
        task_id="previous" if event_type == EventType.STUDY else None,
    )


@pytest.mark.parametrize(
    "event_type",
    [
        EventType.PERSONAL,
        EventType.OTHER,
        EventType.UNIVERSITY,
        EventType.STUDY,
    ],
)
def test_local_events_and_saved_study_blocks_are_reserved(event_type):
    existing = local_event(event_type)
    result = scheduler.generate_schedule(
        [task()], [], SETTINGS, Schedule(events=[existing]), now=NOW
    )
    assert result.events
    assert result.events[0].start == existing.end
    assert all(
        event.end <= existing.start or event.start >= existing.end
        for event in result.events
    )
    if event_type == EventType.STUDY:
        minutes = sum((e.end - e.start).seconds // 60 for e in result.events)
        assert minutes + 60 <= SETTINGS.daily_study_minutes


def test_recurring_classes_are_reserved():
    recurring = RecurringClass(
        id="class",
        title="Пара",
        day_of_week=NOW.weekday(),
        start_time="08:00",
        end_time="10:00",
    )
    result = scheduler.generate_schedule(
        [task()], [recurring], SETTINGS, now=NOW
    )
    assert result.events
    assert result.events[0].start == datetime(2026, 1, 5, 10)


def test_plan_and_confirmation_do_not_connect_to_google(monkeypatch, tmp_path):
    monkeypatch.setenv("GOOGLE_CALENDAR_CREDENTIALS", str(tmp_path / "absent"))
    monkeypatch.setenv("GOOGLE_CALENDAR_TOKEN_PATH", str(tmp_path / "absent2"))

    def unexpected_call(*_args, **_kwargs):
        pytest.fail("Planning must not use Google Calendar")

    monkeypatch.setattr(GoogleCalendarClient, "__init__", unexpected_call)
    monkeypatch.setattr(GoogleCalendarClient, "list_events", unexpected_call)
    monkeypatch.setattr(
        graph, "extract_details", lambda **_: ExtractionResult()
    )
    monkeypatch.setattr(
        graph,
        "analyze_task",
        lambda item: item.model_copy(update={"priority": Priority.MEDIUM}),
    )
    monkeypatch.setattr(
        graph,
        "detect_intent",
        lambda **_: IntentResult(
            intent=IntentType.CONFIRM_OPERATION, explanation=""
        ),
    )
    existing = local_event(EventType.PERSONAL)
    result = graph.run_assistant(
        "120 минут",
        now=NOW,
        settings=SETTINGS,
        schedule=Schedule(events=[existing]),
        draft_intent={
            "intent": IntentType.ADD_TASK.value,
            "awaiting_field": "task_daily_study_minutes",
            "data": {
                "task_title": "Задача",
                "task_subject": "Python",
                "task_deadline": END.isoformat(),
                "task_difficulty": 3,
                "task_difficulty_asked": True,
            },
        },
    )
    operation = result["proposed_operation"]
    assert operation["events"]
    assert operation["events"][0]["start"].startswith("2026-01-05T09:00")
    assert "Google Calendar" not in result["response"]
    confirmation = graph.run_assistant("да", pending_operation=operation)
    assert confirmation["confirmed_operation"] == operation


def test_display_hide_restore_do_not_affect_planning(tmp_path, monkeypatch):
    google_event = {
        "id": "google:primary:one",
        "title": "Встреча",
        "start": NOW,
        "end": NOW + timedelta(hours=2),
        "source": "google_calendar",
    }
    displayed = [google_event]
    preferences = tmp_path / "hidden.json"

    def unexpected_call(*_args, **_kwargs):
        pytest.fail("Planning must not fetch Google events")

    monkeypatch.setattr(GoogleCalendarClient, "__init__", unexpected_call)

    def planned_interval():
        result = scheduler.generate_schedule([task()], [], SETTINGS, now=NOW)
        assert result.events
        return result.events[0].start, result.events[0].end

    original = planned_interval()
    assert original == (NOW, NOW + timedelta(hours=2))
    assert visible_google_events(displayed, set()) == displayed
    hidden = hide_google_event(google_event["id"], preferences)
    assert visible_google_events(displayed, hidden) == []
    assert planned_interval() == original
    restored = restore_google_event(google_event["id"], preferences)
    assert visible_google_events(displayed, restored) == displayed
    assert planned_interval() == original


def test_display_client_handles_pages_and_time_zones(tmp_path, monkeypatch):
    client = GoogleCalendarClient(
        credentials_path=tmp_path / "unused", token_path=tmp_path / "unused"
    )
    calls = []

    def run(method, args):
        calls.append((method, args))
        if "pageToken" not in args:
            return {
                "timeZone": "Europe/Moscow",
                "nextPageToken": "next",
                "events": [
                    {
                        "id": "all",
                        "start": {"date": "2026-01-05"},
                        "end": {"date": "2026-01-06"},
                    }
                ],
            }
        return {
            "events": [
                {
                    "id": "timed",
                    "start": "2026-01-05T12:00:00+09:00",
                    "end": "2026-01-05T13:00:00+09:00",
                }
            ]
        }

    monkeypatch.setattr(client, "_run", run)
    events = client.list_events(NOW, END)
    expected = datetime(2026, 1, 5, tzinfo=ZoneInfo("Europe/Moscow"))
    assert events[0]["start"] == expected.astimezone().replace(tzinfo=None)
    assert events[1]["start"] == datetime.fromisoformat(
        "2026-01-05T12:00:00+09:00"
    ).astimezone().replace(tzinfo=None)
    assert len(calls) == 2
    assert calls[1][1]["pageToken"] == "next"


def test_display_client_rejects_repeated_pages(tmp_path, monkeypatch):
    client = GoogleCalendarClient(
        credentials_path=tmp_path / "unused", token_path=tmp_path / "unused"
    )
    monkeypatch.setattr(
        client, "_run", lambda *_: {"events": [], "nextPageToken": "repeat"}
    )
    with pytest.raises(GoogleCalendarError):
        client.list_events(NOW, END)
