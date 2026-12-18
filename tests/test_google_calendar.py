import json
from datetime import datetime

import pytest

from backend.google_calendar import (
    ALLOWED_TOOLS,
    READONLY_SCOPES,
    FileTokenStorage,
    GoogleCalendarClient,
    GoogleCalendarError,
    _load_client_metadata,
    _to_external_event,
)


def test_token_storage_round_trip(tmp_path):
    import asyncio

    from mcp.shared.auth import OAuthToken

    storage = FileTokenStorage(tmp_path / "private" / "tokens.json")
    token = OAuthToken(access_token="access", token_type="Bearer")
    asyncio.run(storage.set_tokens(token))
    loaded = asyncio.run(storage.get_tokens())
    assert loaded.access_token == "access"
    assert "access" in (tmp_path / "private" / "tokens.json").read_text()


def test_credentials_missing_is_clear(tmp_path):
    client = GoogleCalendarClient(credentials_path=tmp_path / "absent.json")
    with pytest.raises(GoogleCalendarError, match="не найден"):
        client.list_events(datetime(2026, 1, 1), datetime(2026, 1, 2))


def test_credentials_loaded_as_existing_desktop_client(tmp_path):
    credentials = tmp_path / "credentials.json"
    credentials.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "desktop-client.apps.googleusercontent.com",
                    "client_secret": "never-print-this",
                    "redirect_uris": ["http://localhost"],
                }
            }
        )
    )
    metadata = _load_client_metadata(credentials)
    assert metadata["client_id"].startswith("desktop-client.")
    assert metadata["scopes"] == list(READONLY_SCOPES)


def test_events_normalize_without_touching_local_calendar():
    event = _to_external_event(
        {
            "id": "evt",
            "summary": "Лекция",
            "start": {"dateTime": "2026-01-01T10:00:00+03:00"},
            "end": {"dateTime": "2026-01-01T11:00:00+03:00"},
        },
        "primary",
    )
    assert event["id"] == "google:primary:evt"
    assert event["source"] == "google_calendar"
    assert event["title"] == "Лекция"
    assert "create_event" not in ALLOWED_TOOLS


def test_calendar_list_normalizes_calendar_collection():
    from backend.google_calendar import _normalize_events

    assert _normalize_events({"calendars": [{"id": "primary"}]}) == [
        {"id": "primary"}
    ]


def test_list_events_uses_mock_mcp_response(tmp_path):
    import asyncio

    credentials = tmp_path / "credentials.json"
    credentials.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "test.apps.googleusercontent.com",
                    "client_secret": "unused-in-test",
                }
            }
        )
    )

    async def mock_call(method, arguments, _metadata):
        assert method == "list_events"
        assert arguments["calendarId"] == "primary"
        return [
            {
                "id": "1",
                "title": "Test",
                "startTime": "2026-01-01T09:00:00",
                "endTime": "2026-01-01T10:00:00",
            }
        ]

    client = GoogleCalendarClient(
        credentials_path=credentials,
        token_path=tmp_path / "tokens.json",
        client_factory=mock_call,
    )
    events = asyncio.run(
        client._request(
            "list_events",
            {
                "calendarId": "primary",
                "startTime": "2026-01-01",
                "endTime": "2026-01-02",
            },
        )
    )
    assert events[0]["id"] == "1"


@pytest.mark.parametrize(
    "method", ["create_event", "delete_event", "update_event"]
)
def test_write_tools_are_not_allowed(method):
    assert method not in ALLOWED_TOOLS
