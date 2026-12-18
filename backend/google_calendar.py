"""Read-only integration with Google's remote Calendar MCP server."""

import asyncio
import json
import logging
import os
import stat
import subprocess
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from backend.models import EventType

SERVER_URL = "https://calendarmcp.googleapis.com/mcp/v1"
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
ALLOWED_TOOLS = frozenset({"list_calendars", "list_events"})
READONLY_SCOPES = (
    "https://www.googleapis.com/auth/calendar.events.readonly",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
)


class GoogleCalendarError(RuntimeError):
    """Base error for Google Calendar MCP operations."""


class GoogleCalendarAuthError(GoogleCalendarError):
    """OAuth credentials are missing, expired, or rejected."""


class GoogleCalendarConnectionError(GoogleCalendarError):
    """Google Calendar MCP server could not be reached."""


def _mcp_error_leaves(error: Exception) -> list[Exception]:
    if isinstance(error, ExceptionGroup):
        return [
            leaf
            for child in error.exceptions
            for leaf in _mcp_error_leaves(child)
        ]
    return [error]


def _mcp_connection_error(stage: str, error: Exception):
    leaves = _mcp_error_leaves(error)
    kinds = ",".join(sorted({type(item).__name__ for item in leaves}))
    logger.warning("Google Calendar MCP stage=%s errors=%s", stage, kinds)
    if any(isinstance(item, (httpx.TimeoutException, TimeoutError))
           for item in leaves):
        message = "Google Calendar MCP не ответил вовремя. Повторите попытку."
    elif any(isinstance(item, (httpx.ConnectError, ConnectionError))
             for item in leaves):
        message = (
            "Не удалось открыть соединение с Google Calendar MCP. "
            "Проверьте доступность сети и повторите попытку."
        )
    elif any(isinstance(item, httpx.HTTPStatusError) for item in leaves):
        status = next(
            item.response.status_code
            for item in leaves if isinstance(item, httpx.HTTPStatusError)
        )
        message = f"Google Calendar MCP отклонил запрос (HTTP {status})."
    else:
        message = {
            "transport": (
                "Не удалось открыть соединение с Google Calendar MCP."
            ),
            "client_setup": (
                "Не удалось подготовить клиент Google Calendar MCP."
            ),
            "initialize": "Не удалось запустить сессию Google Calendar MCP.",
            "list_tools": "Не удалось получить список инструментов MCP.",
            "call_tool": "Не удалось получить ответ Google Calendar MCP.",
            "response": "Не удалось обработать ответ Google Calendar MCP.",
            "close": "Не удалось завершить сессию Google Calendar MCP.",
        }.get(stage, "Не удалось подключиться к Google Calendar MCP.")
    return GoogleCalendarConnectionError(message)



async def _call_mcp_session(
    server_url, provider, method, arguments, transport, session_type
):
    stage = "transport"

    try:
        print(
            f"\n[MCP] Сервер: {server_url}",
            flush=True,
        )

        async with transport(server_url, auth=provider) as (read, write, _):
            logger.info(
                "Google Calendar MCP stage=transport status=ok"
            )
            print("[MCP] Transport: OK", flush=True)

            async with session_type(read, write) as session:
                stage = "initialize"
                await session.initialize()

                logger.info(
                    "Google Calendar MCP stage=initialize status=ok"
                )
                print("[MCP] Initialize: OK", flush=True)

                stage = "list_tools"
                tools = await session.list_tools()

                available_tools = {
                    item.name for item in tools.tools
                }

                logger.info(
                    "Google Calendar MCP stage=list_tools status=ok"
                )
                print("[MCP] Получен список инструментов", flush=True)

                if method not in ALLOWED_TOOLS or method not in available_tools:
                    raise GoogleCalendarError(
                        "Запрошенный инструмент недоступен или запрещён."
                    )

                stage = "call_tool"

                print(
                    f"[MCP] Вызов инструмента: {method}",
                    flush=True,
                )

                result = await session.call_tool(
                    method,
                    arguments=arguments,
                )

                is_error = getattr(result, "isError", False)

                print(
                    f"[MCP] Инструмент завершён. isError={is_error}",
                    flush=True,
                )

                if is_error:
                    raise GoogleCalendarError(
                        "MCP-инструмент вернул ошибку."
                    )

                stage = "response"

                normalized = _event_page(
                    result,
                    collection=(
                        "events" if method == "list_events" else "calendars"
                    ),
                )

                logger.info(
                    "Google Calendar MCP stage=response status=ok "
                    "method=%s items=%d",
                    method,
                    len(normalized.events),
                )

                print(
                    f"[MCP] Результат {method}: "
                    f"получено объектов — {len(normalized.events)}",
                    flush=True,
                )

                stage = "close"

                return normalized

    except GoogleCalendarError:
        raise

    except Exception as error:
        raise _mcp_connection_error(stage, error) from None


class FileTokenStorage:
    """Small atomic token store with owner-only permissions where supported."""

    def __init__(self, path: Path):
        self.path = path

    async def _get(self, key: str, model):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return model.model_validate(data[key]) if data.get(key) else None
        except (FileNotFoundError, ValueError, OSError, KeyError):
            return None

    async def _set(self, key: str, value) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError, OSError):
            data = {}
        data[key] = value.model_dump(mode="json")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        try:
            temporary.write_text(json.dumps(data), encoding="utf-8")
            try:
                temporary.chmod(stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
            temporary.replace(self.path)
            _restrict_file_permissions(self.path)
        finally:
            if temporary.exists():
                temporary.unlink()

    async def get_tokens(self):
        from mcp.shared.auth import OAuthToken

        return await self._get("tokens", OAuthToken)

    async def set_tokens(self, tokens) -> None:
        await self._set("tokens", tokens)

    async def get_client_info(self):
        from mcp.shared.auth import OAuthClientInformationFull

        return await self._get("client_info", OAuthClientInformationFull)

    async def set_client_info(self, client_info) -> None:
        await self._set("client_info", client_info)


def _token_path() -> Path:
    configured = os.getenv("GOOGLE_CALENDAR_TOKEN_PATH")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".neuroplan" / "google-calendar-tokens.json"


def _restrict_file_permissions(path: Path) -> None:
    """Restrict saved OAuth data to this user on Windows and POSIX."""
    try:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    if os.name == "nt":
        try:
            account = os.getlogin()
            subprocess.run(
                [
                    "icacls",
                    str(path),
                    "/inheritance:r",
                    "/grant:r",
                    f"{account}:(F)",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            # chmod is retained as a fallback if icacls is unavailable.
            pass


def _credentials_path() -> Path:
    return Path(os.getenv("GOOGLE_CALENDAR_CREDENTIALS", "credentials.json"))


def _load_client_metadata(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise GoogleCalendarAuthError(
            "OAuth файл credentials.json не найден. Укажите "
            "GOOGLE_CALENDAR_CREDENTIALS или поместите файл в корень проекта."
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        client = raw.get("installed") or raw.get("web") or raw
        client_id = client["client_id"]
        client_secret = client["client_secret"]
        auth_uri = client.get(
            "auth_uri", "https://accounts.google.com/o/oauth2/auth"
        )
        token_uri = client.get(
            "token_uri", "https://oauth2.googleapis.com/token"
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise GoogleCalendarAuthError(
            "Не удалось прочитать OAuth client из credentials.json."
        ) from error
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_uri": auth_uri,
        "token_uri": token_uri,
        "redirect_uris": client.get("redirect_uris", []),
        "scopes": list(READONLY_SCOPES),
    }


def _normalize_events(
    result: Any, *, collection: str | None = None
) -> list[dict[str, Any]]:
    if getattr(result, "isError", False) or (
        isinstance(result, dict) and result.get("isError")
    ):
        raise GoogleCalendarError("Google Calendar MCP вернул ошибку.")
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        result = structured
    else:
        content = getattr(result, "content", None)
        if content is not None:
            chunks = [
                item.text for item in content if getattr(item, "text", None)
            ]
            if chunks:
                return _events_from_text(
                    "\n".join(chunks), collection=collection
                )
            if not content:
                if collection is None:
                    return []

    if isinstance(result, dict):
        if result.get("structuredContent") is not None:
            result = result["structuredContent"]
        elif "result" in result:
            result = result["result"]
        if isinstance(result, dict):
            keys = (
                (collection,)
                if collection
                else ("events", "calendars", "items")
            )
            values = next((result[key] for key in keys if key in result), None)
            if values is None and collection and not any(
                key in result for key in keys
            ):
                # Empty protobuf collections may be omitted from the response.
                metadata = {"nextPageToken"}
                if collection == "events":
                    metadata.update({
                        "summary", "description", "updated", "timeZone",
                        "accessRole", "defaultReminders",
                    })
                if set(result) <= metadata:
                    values = []
            result = values
    if not isinstance(result, list) or not all(
        isinstance(event, dict) for event in result
    ):
        raise GoogleCalendarError(
            "Не удалось разобрать ответ Google Calendar MCP."
        )
    return result


def _events_from_text(
    text: str, *, collection: str | None = None
) -> list[dict[str, Any]]:
    try:
        payload = json.loads(text)
    except ValueError as error:
        raise GoogleCalendarError(
            "Не удалось разобрать ответ Google Calendar MCP."
        ) from error
    return _normalize_events(payload, collection=collection)


@dataclass
class EventPage:
    events: list[dict[str, Any]]
    next_page_token: str | None = None
    time_zone: str | None = None


def _event_page(result: Any, *, collection: str = "events") -> EventPage:
    if isinstance(result, EventPage):
        return result
    events = _normalize_events(result, collection=collection)
    payload = getattr(result, "structuredContent", None)
    if payload is None:
        content = getattr(result, "content", None)
        if content:
            chunks = [
                item.text for item in content if getattr(item, "text", None)
            ]
            if chunks:
                payload = json.loads("\n".join(chunks))
    if payload is None:
        payload = result
    if (
        isinstance(payload, dict)
        and payload.get("structuredContent") is not None
    ):
        payload = payload["structuredContent"]
    if isinstance(payload, dict) and "result" in payload:
        payload = payload["result"]
    if not isinstance(payload, dict):
        return EventPage(events)
    return EventPage(
        events, payload.get("nextPageToken"), payload.get("timeZone")
    )


def _event_datetime(
    value: Any, calendar_timezone: str | None = None
) -> datetime | None:
    zone = calendar_timezone
    if isinstance(value, dict):
        zone = value.get("timeZone") or zone
        value = value.get("dateTime") or value.get("date")
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None and zone:
            parsed = parsed.replace(tzinfo=ZoneInfo(zone))
        return (
            parsed.astimezone().replace(tzinfo=None)
            if parsed.tzinfo
            else parsed
        )
    except (ValueError, ZoneInfoNotFoundError):
        return None


def _to_external_event(
    event: dict[str, Any], calendar_id: str,
    calendar_timezone: str | None = None,
) -> dict[str, Any] | None:
    start = _event_datetime(
        event.get("startTime") or event.get("start"), calendar_timezone
    )
    end = _event_datetime(
        event.get("endTime") or event.get("end"), calendar_timezone
    )
    title = event.get("summary") or event.get("title") or "(Без названия)"
    event_id = event.get("id")
    if not start or not end or end <= start or not event_id:
        return None
    return {
        "id": f"google:{calendar_id}:{event_id}",
        "calendar_id": calendar_id,
        "title": str(title),
        "description": event.get("description"),
        "start": start,
        "end": end,
        "type": EventType.OTHER.value,
        "source": "google_calendar",
        "html_link": event.get("htmlLink"),
    }


class GoogleCalendarClient:
    """Fetch calendars and events through the remote Streamable HTTP MCP."""

    def __init__(
        self,
        credentials_path: Path | None = None,
        token_path: Path | None = None,
        server_url: str = SERVER_URL,
        client_factory=None,
    ):
        self.credentials_path = credentials_path or _credentials_path()
        self.token_path = token_path or _token_path()
        self.server_url = server_url
        self.client_factory = client_factory

    async def _request(self, method: str, arguments: dict[str, Any]):
        if method not in ALLOWED_TOOLS:
            raise GoogleCalendarError("Разрешено только чтение календаря.")
        metadata = _load_client_metadata(self.credentials_path)
        try:
            from mcp import ClientSession
            from mcp.client.auth import OAuthClientProvider
            from mcp.client.streamable_http import streamablehttp_client
            from mcp.shared.auth import (
                OAuthClientInformationFull,
                OAuthClientMetadata,
            )
        except ImportError as error:
            raise GoogleCalendarConnectionError(
                "Установите зависимость MCP SDK из requirements.txt."
            ) from error

        if self.client_factory:
            return await self.client_factory(method, arguments, metadata)

        callback_data: dict[str, Any] = {}
        received = threading.Event()
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs, urlparse

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                callback_data.update(
                    {
                        key: values[0]
                        for key, values in parse_qs(
                            urlparse(self.path).query
                        ).items()
                        if values
                    }
                )
                received.set()
                self.send_response(200)
                self.end_headers()
                self.wfile.write("Готово. Это окно можно закрыть.".encode())

            def log_message(self, *_args):
                pass

        callback_server = HTTPServer(("127.0.0.1", 0), Handler)
        callback_port = callback_server.server_address[1]
        callback_thread = threading.Thread(
            target=callback_server.serve_forever, daemon=True
        )
        callback_thread.start()

        async def open_browser(url: str) -> None:
            import webbrowser

            if not webbrowser.open(url):
                raise GoogleCalendarAuthError(
                    "Не удалось открыть браузер для авторизации Google."
                )

        async def wait_for_callback():
            if not await asyncio.to_thread(received.wait, 300):
                raise GoogleCalendarAuthError("Время ожидания OAuth истекло.")
            if callback_data.get("error"):
                raise GoogleCalendarAuthError("Google отклонил авторизацию.")
            return callback_data.get("code", ""), callback_data.get("state")

        redirect_uri = f"http://localhost:{callback_port}/callback"
        provider = OAuthClientProvider(
            server_url=self.server_url.removesuffix("/v1"),
            client_metadata=OAuthClientMetadata(
                client_name="NeuroPlan (Google Calendar read only)",
                redirect_uris=[redirect_uri],
                grant_types=["authorization_code", "refresh_token"],
                response_types=["code"],
                token_endpoint_auth_method="client_secret_post",
                scope=" ".join(READONLY_SCOPES),
            ),
            storage=FileTokenStorage(self.token_path),
            redirect_handler=open_browser,
            callback_handler=wait_for_callback,
        )
        client_info = OAuthClientInformationFull(
            client_id=metadata["client_id"],
            client_secret=metadata["client_secret"],
            redirect_uris=[redirect_uri],
            token_endpoint_auth_method="client_secret_post",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
        )
        storage = FileTokenStorage(self.token_path)
        await storage.set_client_info(client_info)
        try:
            return await _call_mcp_session(
                self.server_url, provider, method, arguments,
                streamablehttp_client, ClientSession,
            )
        finally:
            callback_server.shutdown()
            callback_server.server_close()
            callback_thread.join(timeout=2)

    def _run(self, method: str, arguments: dict[str, Any]):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise GoogleCalendarConnectionError(
                "Синхронный клиент нельзя вызвать из активного event loop."
            )
        try:
            return asyncio.run(self._request(method, arguments))
        except GoogleCalendarError:
            raise
        except Exception as error:
            message = str(error).lower()
            if any(
                word in message
                for word in ("oauth", "token", "401", "403", "auth")
            ):
                raise GoogleCalendarAuthError(
                    "Google отклонил авторизацию. Переподключите календарь."
                ) from error
            raise _mcp_connection_error("client_setup", error) from None

    def list_calendars(self) -> list[dict[str, Any]]:
        return [
            calendar
            for page in self._pages("list_calendars", {}, "calendars")
            for calendar in page.events
        ]

    def _pages(self, method: str, arguments: dict, collection: str):
        arguments = arguments.copy()
        seen_tokens = set()
        while True:
            page = _event_page(
                self._run(method, arguments.copy()), collection=collection
            )
            yield page
            token = page.next_page_token
            if not token:
                break
            if not isinstance(token, str) or token in seen_tokens:
                raise GoogleCalendarError(
                    "Некорректная страница Google Calendar."
                )
            seen_tokens.add(token)
            arguments["pageToken"] = token

    def list_events(
        self, start: datetime, end: datetime, calendar_id: str = "primary",
        *, strict: bool = False,
    ) -> list[dict[str, Any]]:
        if end <= start:
            raise ValueError("Конец периода должен быть позже начала.")
        arguments = {
            "calendarId": calendar_id,
            "startTime": start.isoformat(),
            "endTime": end.isoformat(),
        }
        events = []
        for page in self._pages("list_events", arguments, "events"):
            for item in page.events:
                if item.get("status") == "cancelled":
                    continue
                if strict and item.get("recurrence") and not item.get(
                    "recurringEventId"
                ):
                    raise GoogleCalendarError(
                        "Не удалось определить все повторения Google-события."
                    )
                event = _to_external_event(item, calendar_id, page.time_zone)
                if event:
                    events.append(event)
                elif strict:
                    raise GoogleCalendarError(
                        "Не удалось определить время Google-события."
                    )
        return events
