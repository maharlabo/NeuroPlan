from datetime import datetime
from types import SimpleNamespace

import pytest

from backend.google_calendar import (
    GoogleCalendarClient,
    GoogleCalendarError,
    _normalize_events,
    _to_external_event,
)


def test_structured_result_without_text_is_loaded():
    events = [{"id": "event-1"}]
    result = SimpleNamespace(
        isError=False, content=[], structuredContent={"events": events}
    )

    assert _normalize_events(result) == events


def test_text_result_is_normalized():
    result = SimpleNamespace(
        content=[SimpleNamespace(text='{"events": [{"id": "one"}]}')]
    )

    assert _normalize_events(result) == [{"id": "one"}]


def test_malformed_text_result_reports_an_error():
    result = SimpleNamespace(content=[SimpleNamespace(text="{invalid")])

    with pytest.raises(GoogleCalendarError, match="разобрать"):
        _normalize_events(result)


def test_mcp_error_is_reported():
    result = SimpleNamespace(isError=True, content=[])

    with pytest.raises(GoogleCalendarError, match="вернул ошибку"):
        _normalize_events(result)


@pytest.mark.parametrize("result", [[], {"events": []}])
def test_empty_event_results_are_valid(result):
    assert _normalize_events(result) == []


@pytest.mark.parametrize(
    "result", [None, {"events": None}, {"unexpected": []}, [None]]
)
def test_malformed_event_results_report_an_error(result):
    with pytest.raises(GoogleCalendarError, match="разобрать"):
        _normalize_events(result)


@pytest.mark.parametrize(
    "event",
    [
        {"id": "one", "start": "invalid", "end": "2026-01-05T11:00:00"},
        {"id": "two", "start": "2026-01-05T11:00:00", "end": "2026-01-05"},
        {"start": "2026-01-05", "end": "2026-01-06"},
    ],
)
def test_incomplete_or_invalid_events_are_skipped(event):
    assert _to_external_event(event, "primary") is None


def test_list_events_formats_mock_results(tmp_path, monkeypatch):
    client = GoogleCalendarClient(
        credentials_path=tmp_path / "unused", token_path=tmp_path / "unused"
    )
    calls = []

    def mock_run(method, arguments):
        calls.append((method, arguments))
        return [
            {
                "id": "one",
                "summary": "Встреча",
                "start": "2026-01-05T10:00:00",
                "end": "2026-01-05T11:00:00",
            },
            {"id": "incomplete", "start": "invalid"},
        ]

    monkeypatch.setattr(client, "_run", mock_run)
    events = client.list_events(
        datetime(2026, 1, 5), datetime(2026, 1, 6), "primary"
    )

    assert len(events) == 1
    assert events[0]["id"] == "google:primary:one"
    assert events[0]["start"] == datetime(2026, 1, 5, 10)
    assert calls == [
        (
            "list_events",
            {
                "calendarId": "primary",
                "startTime": "2026-01-05T00:00:00",
                "endTime": "2026-01-06T00:00:00",
            },
        )
    ]
