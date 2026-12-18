from datetime import date, datetime

from backend.models import CalendarEvent, EventType
from frontend.components import schedule_view


def _google_event(event_id, title, start, end):
    return {
        "id": event_id,
        "calendar_id": "primary",
        "title": title,
        "description": "Описание",
        "start": start,
        "end": end,
        "source": "google_calendar",
    }


def test_google_event_dictionary_converts_and_renders_read_only():
    raw_event = _google_event(
        "google:primary:123",
        "Встреча",
        datetime(2026, 1, 5, 10),
        datetime(2026, 1, 5, 11),
    )

    event = schedule_view._google_display_event(raw_event)

    assert event.id == raw_event["id"]
    assert event.title == "Встреча"
    assert event.start == raw_event["start"]

    prepared = schedule_view._prepare_events(
        [], [], [date(2026, 1, 5)], [raw_event, raw_event]
    )
    google_items = [
        item for item in prepared if item["event_kind"] == "google"
    ]
    assert len(google_items) == 1

    item = google_items[0]
    item.update(lane=0, lane_count=1)
    html = schedule_view._render_event(item, datetime(2026, 1, 5))

    assert 'class="week-google-badge">Google</span>' in html
    assert 'data-event-kind="google"' in html
    assert 'data-action="delete"' not in html
    assert 'data-action="hide"' in html
    assert "Скрыть из расписания" in html


def test_week_grid_shows_only_google_events_in_selected_week(monkeypatch):
    monkeypatch.setattr(
        schedule_view,
        "_event_calendar_component",
        lambda html, **_kwargs: html,
    )
    visible = _google_event(
        "google:primary:visible",
        "Видимое событие",
        datetime(2026, 1, 5, 10),
        datetime(2026, 1, 5, 11),
    )
    next_week = _google_event(
        "google:primary:next",
        "Следующая неделя",
        datetime(2026, 1, 12, 10),
        datetime(2026, 1, 12, 11),
    )

    html = schedule_view.render_week_view(
        events=[],
        google_events=[visible, next_week],
        week_start=date(2026, 1, 5),
    )

    assert "Видимое событие" in html
    assert "Следующая неделя" not in html


def test_first_week_grid_load_displays_every_imported_event(monkeypatch):
    monkeypatch.setattr(
        schedule_view,
        "_event_calendar_component",
        lambda html, **_kwargs: html,
    )
    events = [
        _google_event(
            "google:primary:one",
            "Первое событие",
            datetime(2026, 1, 5, 10),
            datetime(2026, 1, 5, 11),
        ),
        _google_event(
            "google:primary:two",
            "Второе событие",
            datetime(2026, 1, 6, 12),
            datetime(2026, 1, 6, 13),
        ),
    ]

    html = schedule_view.render_week_view(
        events=[], google_events=events, week_start=date(2026, 1, 5)
    )

    assert "Первое событие" in html
    assert "Второе событие" in html


def test_google_import_default_period_matches_selected_calendar_week():
    assert schedule_view.calendar_week_bounds(today=date(2026, 1, 7)) == (
        date(2026, 1, 5),
        date(2026, 1, 11),
    )
    assert schedule_view.calendar_week_bounds(
        week_offset=1, today=date(2026, 1, 7)
    ) == (
        date(2026, 1, 12),
        date(2026, 1, 18),
    )


def test_google_import_period_tracks_week_until_user_changes_it():
    first_week = (date(2026, 1, 5), date(2026, 1, 11))
    next_week = (date(2026, 1, 12), date(2026, 1, 18))
    state = {}

    schedule_view.sync_google_calendar_period(state, first_week)
    assert state["google_calendar_period"] == first_week

    schedule_view.sync_google_calendar_period(state, next_week)
    assert state["google_calendar_period"] == next_week

    custom_period = (date(2026, 2, 1), date(2026, 2, 7))
    state["google_calendar_period"] = custom_period
    schedule_view.sync_google_calendar_period(state, first_week)
    assert state["google_calendar_period"] == custom_period


def test_local_and_google_events_have_separate_actions(monkeypatch):
    monkeypatch.setattr(
        schedule_view,
        "_event_calendar_component",
        lambda html, **_kwargs: html,
    )
    local = CalendarEvent(
        id="local-1",
        title="Локальный блок",
        start=datetime(2026, 1, 5, 9),
        end=datetime(2026, 1, 5, 10),
        type=EventType.STUDY,
    )
    google = _google_event(
        "google:primary:one",
        "Встреча Google",
        datetime(2026, 1, 5, 10),
        datetime(2026, 1, 5, 11),
    )

    prepared = schedule_view._prepare_events(
        [local], [], [date(2026, 1, 5)], [google]
    )
    assert [(item["event"].id, item["event_kind"]) for item in prepared] == [
        ("local-1", "event"),
        ("google:primary:one", "google"),
    ]
    html = schedule_view.render_week_view(
        events=[local], google_events=[google], week_start=date(2026, 1, 5)
    )
    assert "Локальный блок" in html and "Встреча Google" in html
    assert 'data-action="delete" data-event-id="local-1"' in html
    assert 'data-action="hide" data-event-id="google:primary:one"' in html
