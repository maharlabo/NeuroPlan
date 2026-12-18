import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest

from backend.google_calendar import (
    GoogleCalendarClient,
    GoogleCalendarConnectionError,
    GoogleCalendarError,
    _call_mcp_session,
)


@asynccontextmanager
async def transport(_url, **_kwargs):
    yield "read", "write", lambda: None


class Session:
    def __init__(self, _read, _write):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def initialize(self):
        pass

    async def list_tools(self):
        return SimpleNamespace(tools=[SimpleNamespace(name="list_calendars")])

    async def call_tool(self, name, arguments):
        assert name == "list_calendars"
        assert arguments == {}
        return SimpleNamespace(
            isError=False, structuredContent={"calendars": [{"id": "primary"}]}
        )


def call(session=Session, connection=transport, method="list_calendars"):
    return asyncio.run(
        _call_mcp_session("unused", None, method, {}, connection, session)
    )


def test_mcp_session_returns_calendar_list():
    assert call().events == [{"id": "primary"}]


@pytest.mark.parametrize(
    ("stage", "error", "message"),
    [
        ("initialize", httpx.ConnectError("private detail"), "соединение"),
        ("list_tools", httpx.ReadTimeout("private detail"), "вовремя"),
        ("call_tool", RuntimeError("private detail"), "ответ"),
    ],
)
def test_failure_reports_stage_without_exception_details(
    monkeypatch, caplog, stage, error, message
):
    async def fail(*_args, **_kwargs):
        raise ExceptionGroup("private group", [error])

    monkeypatch.setattr(Session, stage, fail)
    with pytest.raises(GoogleCalendarConnectionError, match=message) as caught:
        call()
    assert f"stage={stage}" in caplog.text
    assert type(error).__name__ in caplog.text
    assert "private" not in caplog.text
    assert "private" not in str(caught.value)


def test_transport_failure_before_session(caplog):
    @asynccontextmanager
    async def unavailable(*_args, **_kwargs):
        raise httpx.ConnectError("private detail")
        yield

    with pytest.raises(GoogleCalendarConnectionError, match="соединение"):
        call(connection=unavailable)
    assert "stage=transport" in caplog.text
    assert "private" not in caplog.text


def test_missing_tool_is_reported():
    with pytest.raises(GoogleCalendarError, match="недоступен"):
        call(method="list_events")


def test_synchronous_client_reports_setup_failure(
    tmp_path, monkeypatch, caplog
):
    client = GoogleCalendarClient(
        credentials_path=tmp_path / "unused", token_path=tmp_path / "unused"
    )

    async def fail(*_args, **_kwargs):
        raise RuntimeError("private detail")

    monkeypatch.setattr(client, "_request", fail)
    with pytest.raises(GoogleCalendarConnectionError, match="подготовить"):
        client.list_calendars()
    assert "stage=client_setup" in caplog.text
    assert "private" not in caplog.text
