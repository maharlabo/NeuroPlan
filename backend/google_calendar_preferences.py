"""Local Google Calendar display preferences, separate from schedule data."""

import json
from pathlib import Path

HIDDEN_EVENTS_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "google_calendar_hidden.json"
)


def load_hidden_google_event_ids(path: Path | None = None) -> set[str]:
    """Return Google event IDs hidden from NeuroPlan's calendar view."""
    source = path or HIDDEN_EVENTS_PATH
    try:
        values = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(
            "Не удалось прочитать список скрытых Google-событий."
        ) from error

    if not isinstance(values, list) or not all(
        isinstance(value, str) for value in values
    ):
        raise ValueError("Некорректный список скрытых Google-событий.")
    return set(values)


def save_hidden_google_event_ids(
    event_ids: set[str], path: Path | None = None
) -> None:
    """Atomically store hidden IDs without touching the local schedule."""
    target = path or HIDDEN_EVENTS_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    try:
        temporary.write_text(
            json.dumps(sorted(event_ids), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()


def hide_google_event(event_id: str, path: Path | None = None) -> set[str]:
    hidden_ids = load_hidden_google_event_ids(path)
    hidden_ids.add(event_id)
    save_hidden_google_event_ids(hidden_ids, path)
    return hidden_ids


def restore_google_event(event_id: str, path: Path | None = None) -> set[str]:
    hidden_ids = load_hidden_google_event_ids(path)
    hidden_ids.discard(event_id)
    save_hidden_google_event_ids(hidden_ids, path)
    return hidden_ids


def visible_google_events(
    events: list[dict], hidden_ids: set[str]
) -> list[dict]:
    """Filter events only for the NeuroPlan calendar grid."""
    visible, _hidden = partition_google_events(events, hidden_ids)
    return visible


def partition_google_events(
    events: list[dict], hidden_ids: set[str]
) -> tuple[list[dict], list[dict]]:
    """Deduplicate an MCP result and separate display groups by hidden ID."""
    visible = []
    hidden = []
    seen_ids = set()
    for event in events:
        event_id = str(event.get("id", ""))
        if event_id and event_id in seen_ids:
            continue
        if event_id:
            seen_ids.add(event_id)
        if event_id in hidden_ids:
            hidden.append(event)
        else:
            visible.append(event)
    return visible, hidden
