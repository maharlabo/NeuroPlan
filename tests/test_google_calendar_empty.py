from datetime import date, datetime
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.google_calendar import GoogleCalendarClient, GoogleCalendarError

START = datetime(2026, 1, 5)
END = datetime(2026, 1, 6)
PERIOD = (date(2026, 1, 5), date(2026, 1, 5))


@pytest.fixture
def page(monkeypatch):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    monkeypatch.syspath_prepend(str(frontend))
    return import_module("frontend.pages.schedule")


@pytest.fixture
def client(tmp_path):
    return GoogleCalendarClient(
        credentials_path=tmp_path / "unused", token_path=tmp_path / "unused"
    )


def test_nonempty_and_empty_event_results(client, monkeypatch):
    responses = iter([
        {"events": [{
            "id": "one", "summary": "Встреча",
            "start": "2026-01-05T10:00:00", "end": "2026-01-05T11:00:00",
        }]},
        SimpleNamespace(isError=False, structuredContent={"events": []}),
        SimpleNamespace(isError=False, structuredContent={"timeZone": "UTC"}),
        SimpleNamespace(isError=False, content=[SimpleNamespace(text="{}")]),
    ])
    monkeypatch.setattr(client, "_run", lambda *_: next(responses))
    events = client.list_events(START, END)
    assert len(events) == 1
    assert events[0]["id"] == "google:primary:one"
    for _ in range(3):
        assert client.list_events(START, END) == []


def test_empty_calendars_and_pagination(client, monkeypatch):
    responses = iter([
        {"calendars": []},
        {},
        {"calendars": [], "nextPageToken": "next"},
        {"calendars": [{"id": "primary"}]},
    ])
    calls = []

    def run(method, args):
        calls.append((method, args))
        return next(responses)

    monkeypatch.setattr(client, "_run", run)
    assert client.list_calendars() == []
    assert client.list_calendars() == []
    assert client.list_calendars() == [{"id": "primary"}]
    assert calls[-1] == ("list_calendars", {"pageToken": "next"})


def test_empty_calendar_and_empty_events_have_distinct_ui_states(
    page, client, monkeypatch
):
    calls = []
    calendars = iter([[], [{"id": "primary"}]])

    def list_calendars():
        return next(calendars)

    def list_events(*_args):
        calls.append("events")
        return []

    monkeypatch.setattr(client, "list_calendars", list_calendars)
    monkeypatch.setattr(client, "list_events", list_events)
    monkeypatch.setattr(page, "GoogleCalendarClient", lambda: client)
    state = {}
    page._load_google_events(state, PERIOD, "primary")
    assert state["google_calendar_no_calendars"] is True
    assert state["google_calendar_error"] is None
    assert not calls
    page._load_google_events(state, PERIOD, "primary")
    assert "google_calendar_no_calendars" not in state
    assert state["google_calendar_events"] == []
    assert state["google_calendar_error"] is None
    assert calls == ["events"]


def test_manual_calendar_id_can_be_used_outside_calendar_list(
    page, client, monkeypatch
):
    monkeypatch.setattr(client, "list_calendars", lambda: [])
    monkeypatch.setattr(client, "list_events", lambda *_: [])
    monkeypatch.setattr(page, "GoogleCalendarClient", lambda: client)
    state = {}
    page._load_google_events(state, PERIOD, "shared-calendar")
    assert state["google_calendar_events"] == []
    assert state["google_calendar_error"] is None
    assert "google_calendar_no_calendars" not in state


@pytest.mark.parametrize("stage", ["list_calendars", "list_events"])
def test_mcp_error_is_not_treated_as_empty(page, client, monkeypatch, stage):
    monkeypatch.setattr(client, "list_calendars", lambda: [{"id": "primary"}])
    monkeypatch.setattr(client, "list_events", lambda *_: [])

    def fail(*_args):
        raise GoogleCalendarError("Ошибка MCP")

    monkeypatch.setattr(client, stage, fail)
    monkeypatch.setattr(page, "GoogleCalendarClient", lambda: client)
    state = {
        "google_calendar_no_calendars": True, "google_calendar_events": []
    }
    page._load_google_events(state, PERIOD, "primary")
    assert state["google_calendar_error"] == "Ошибка MCP"
    assert "google_calendar_no_calendars" not in state
    assert "google_calendar_events" not in state


@pytest.mark.parametrize("payload", [
    {"events": None}, {"unexpected": []}, {"calendars": []},
    SimpleNamespace(isError=True, structuredContent={"events": []}),
    SimpleNamespace(isError=False, content=[]),
])
def test_invalid_or_failed_event_response_remains_an_error(
    client, monkeypatch, payload
):
    monkeypatch.setattr(client, "_run", lambda *_: payload)
    with pytest.raises(GoogleCalendarError):
        client.list_events(START, END)
