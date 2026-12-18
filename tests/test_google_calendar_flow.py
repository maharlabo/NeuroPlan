from datetime import date, datetime
from importlib import import_module
from pathlib import Path

import pytest

from backend import storage
from backend.google_calendar import GoogleCalendarError
from backend.google_calendar_preferences import (
    hide_google_event,
    load_hidden_google_event_ids,
    restore_google_event,
    visible_google_events,
)
from backend.models import CalendarEvent, EventType, Schedule


@pytest.fixture
def schedule_page(monkeypatch):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    monkeypatch.syspath_prepend(str(frontend))
    return import_module("frontend.pages.schedule")


def google_event():
    return {
        "id": "google:primary:one",
        "title": "Встреча",
        "start": datetime(2026, 1, 5, 10),
        "end": datetime(2026, 1, 5, 11),
        "source": "google_calendar",
    }


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (GoogleCalendarError("Ошибка загрузки"), "Ошибка загрузки"),
        (
            RuntimeError("unexpected"),
            "Не удалось загрузить события Google Calendar.",
        ),
    ],
)
def test_failed_reload_clears_stale_events_and_can_recover(
    schedule_page, monkeypatch, error, message
):
    event = google_event()
    outcomes = iter([error, [event], []])
    calls = []

    class MockClient:
        def list_calendars(self):
            return [{"id": "primary"}]

        def list_events(self, start, end, calendar_id):
            calls.append((start, end, calendar_id))
            result = next(outcomes)
            if isinstance(result, Exception):
                raise result
            return result

    monkeypatch.setattr(schedule_page, "GoogleCalendarClient", MockClient)
    state = {"google_calendar_events": [event], "local": "unchanged"}
    period = (date(2026, 1, 5), date(2026, 1, 11))

    schedule_page._load_google_events(state, period, "primary")

    assert "google_calendar_events" not in state
    assert state["google_calendar_error"] == message
    assert state["local"] == "unchanged"

    schedule_page._load_google_events(state, period, "primary")
    assert state["google_calendar_events"] == [event]
    assert state["google_calendar_error"] is None
    schedule_page._load_google_events(state, period, "primary")
    assert state["google_calendar_events"] == []
    assert state["google_calendar_error"] is None
    assert calls == [
        (datetime(2026, 1, 5), datetime(2026, 1, 12), "primary")
    ] * 3


def test_hide_reload_and_restore_preserve_local_schedule(
    schedule_page, tmp_path, monkeypatch
):
    data_dir = tmp_path / "local"
    preferences = tmp_path / "hidden.json"
    monkeypatch.setattr(storage, "DATA_DIR", data_dir)
    local_event = CalendarEvent(
        id="local-1",
        title="Учёба",
        start=datetime(2026, 1, 5, 9),
        end=datetime(2026, 1, 5, 10),
        type=EventType.STUDY,
    )
    storage.save_schedule(Schedule(events=[local_event]))
    original = (data_dir / "schedule.json").read_bytes()
    event = google_event()

    class MockClient:
        def list_calendars(self):
            return [{"id": "primary"}]

        def list_events(self, *_args):
            return [event.copy()]

    monkeypatch.setattr(schedule_page, "GoogleCalendarClient", MockClient)
    period = (date(2026, 1, 5), date(2026, 1, 11))
    state = {}
    schedule_page._load_google_events(state, period, "primary")
    hide_google_event(event["id"], preferences)

    # A new session loads the same external event and retains the preference.
    restarted = {}
    schedule_page._load_google_events(restarted, period, "primary")
    hidden_ids = load_hidden_google_event_ids(preferences)
    assert restarted["google_calendar_events"] == [event]
    events = restarted["google_calendar_events"]
    visible = visible_google_events(events, hidden_ids)
    assert visible == []

    restored_ids = restore_google_event(event["id"], preferences)
    visible = visible_google_events(events, restored_ids)
    assert visible == [event]
    assert (data_dir / "schedule.json").read_bytes() == original
    assert storage.load_schedule().events == [local_event]
