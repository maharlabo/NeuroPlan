from datetime import datetime

from backend.google_calendar_preferences import (
    hide_google_event,
    load_hidden_google_event_ids,
    partition_google_events,
    restore_google_event,
    visible_google_events,
)


def test_refetch_keeps_hidden_event_in_result_but_filters_calendar(tmp_path):
    preferences_file = tmp_path / "google_calendar_hidden.json"
    hidden_event_id = "google:primary:hidden-event"
    hide_google_event(hidden_event_id, preferences_file)

    # Simulate a fresh MCP response after restarting the application.
    refetched_events = [
        {"id": hidden_event_id, "title": "Already hidden"},
        {"id": "google:primary:visible-event", "title": "Still visible"},
    ]
    hidden_ids_after_restart = load_hidden_google_event_ids(preferences_file)
    visible = visible_google_events(refetched_events, hidden_ids_after_restart)

    # Loading MCP data never removes records or clears the hidden ID.
    assert len(refetched_events) == 2
    assert hidden_event_id in hidden_ids_after_restart
    assert [event["id"] for event in visible] == [
        "google:primary:visible-event"
    ]


def test_first_import_has_no_restore_candidates_and_no_duplicates():
    event = {"id": "google:primary:1", "title": "First import"}
    fetched_events = [event, event.copy()]

    visible, hidden = partition_google_events(fetched_events, set())

    assert [item["id"] for item in visible] == ["google:primary:1"]
    assert hidden == []

    # A subsequent fetch produces the same single display row and does not
    # turn active items into hidden or restored items.
    visible_again, hidden_again = partition_google_events(
        [event.copy(), event.copy()], set()
    )
    assert visible_again == [event]
    assert hidden_again == []


def test_restore_makes_refetched_event_visible_again(tmp_path):
    preferences_file = tmp_path / "google_calendar_hidden.json"
    hidden_event_id = "google:primary:event-to-restore"
    hide_google_event(hidden_event_id, preferences_file)
    refetched_events = [{"id": hidden_event_id, "title": "Restored"}]

    assert (
        visible_google_events(
            refetched_events,
            load_hidden_google_event_ids(preferences_file),
        )
        == []
    )

    restored_ids = restore_google_event(hidden_event_id, preferences_file)
    assert hidden_event_id not in restored_ids
    assert (
        visible_google_events(refetched_events, restored_ids)
        == refetched_events
    )


def test_hidden_filter_does_not_change_event_records():
    event = {
        "id": "google:primary:1",
        "title": "Read-only event",
        "start": datetime(2026, 1, 5, 10),
    }
    result = visible_google_events([event], set())
    assert result == [event]
    assert event["title"] == "Read-only event"
