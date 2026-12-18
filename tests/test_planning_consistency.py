from collections import defaultdict
from datetime import datetime, timedelta

import pytest

from backend import graph, service, storage
from backend.agents.intent import IntentType
from backend.agents.scheduler import generate_schedule, study_minutes_on_day
from backend.models import (
    CalendarEvent,
    EventType,
    Priority,
    Schedule,
    Task,
    UserSettings,
)

NOW = datetime(2026, 12, 20, 8)
SETTINGS = UserSettings(
    daily_study_minutes=360,
    daily_start_time="08:00",
    daily_end_time="20:00",
    daily_commute_minutes=0,
    daily_rest_minutes=0,
)


def make_task(task_id, title="Контрольная", target=120):
    return Task(
        id=task_id, title=title, subject="Python",
        deadline=datetime(2026, 12, 21, 18),
        daily_study_target_minutes=target, difficulty=3,
        priority=Priority.MEDIUM,
    )


def study(event_id, task_id, start=NOW, minutes=60):
    return CalendarEvent(
        id=event_id, title="Учебный блок", type=EventType.STUDY,
        task_id=task_id, start=start, end=start + timedelta(minutes=minutes),
    )


def test_adding_task_preserves_existing_blocks(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    old_tasks = [make_task("python"), make_task("another", "Python")]
    old_events = [study("old-1", "python"), study(
        "old-2", "another", NOW + timedelta(hours=2)
    )]
    existing = Schedule(events=old_events)
    storage.save_tasks(old_tasks)
    storage.save_schedule(existing)
    storage.save_settings(SETTINGS)
    monkeypatch.setattr(
        graph, "analyze_task",
        lambda task: task.model_copy(update={"priority": Priority.MEDIUM}),
    )
    result = graph.prepare_operation_node({
        "intent": IntentType.ADD_TASK.value, "now": NOW,
        "tasks": old_tasks, "schedule": existing, "settings": SETTINGS,
        "extracted_data": {
            "task_title": "математика", "task_subject": "Математика",
            "task_deadline": "2026-12-21T18:00:00",
            "task_difficulty_asked": True, "task_difficulty": 3,
            "task_daily_study_minutes": 120,
        },
    })
    operation = result["proposed_operation"]
    new_id = operation["task"]["id"]
    assert operation["events"]
    assert {e["task_id"] for e in operation["events"]} == {new_id}
    assert storage.load_schedule() == existing
    service.apply_operation(operation)
    saved = storage.load_schedule()
    assert saved.events[:len(old_events)] == old_events
    assert len(storage.load_tasks()) == 3
    assert len(saved.events) == len(old_events) + len(operation["events"])


def test_repeated_planning_does_not_duplicate_saved_blocks():
    task = make_task("one")
    first = generate_schedule([task], [], SETTINGS, now=NOW)
    assert first.events
    second = generate_schedule(
        [task], [], SETTINGS, existing_schedule=first, now=NOW
    )
    assert second.events == []
    assert second.unallocated_minutes == 0


def test_task_and_total_daily_limits_include_saved_blocks():
    tasks = [make_task(str(i)) for i in range(4)]
    saved = [study("existing", tasks[0].id)]
    result = generate_schedule(
        tasks, [], SETTINGS, existing_schedule=Schedule(events=saved), now=NOW
    )
    all_events = saved + result.events
    by_task = defaultdict(int)
    for event in all_events:
        by_task[event.task_id] += int((event.end - event.start).seconds // 60)
    assert all(value <= 120 for value in by_task.values())
    assert study_minutes_on_day(NOW.date(), all_events) == 360
    assert result.unallocated_minutes == 120
    assert not result.is_feasible


def test_shortage_is_reported_without_overloading_other_days():
    task = make_task("one")
    task.deadline = datetime(2026, 12, 23, 18)
    busy = CalendarEvent(
        id="busy", title="Занято", type=EventType.PERSONAL,
        start=NOW, end=datetime(2026, 12, 20, 20),
    )
    result = generate_schedule(
        [task], [], SETTINGS, Schedule(events=[busy]), now=NOW
    )
    assert study_minutes_on_day(datetime(2026, 12, 21).date(), result.events) == 120
    assert study_minutes_on_day(datetime(2026, 12, 22).date(), result.events) == 120
    assert result.unallocated_minutes == 120
    assert result.warnings
    assert not result.is_feasible


def test_existing_overnight_study_counts_on_each_day():
    saved = study("night", "one", datetime(2026, 12, 19, 23, 30), 90)
    assert study_minutes_on_day(datetime(2026, 12, 19).date(), [saved]) == 30
    assert study_minutes_on_day(NOW.date(), [saved]) == 60
    result = generate_schedule(
        [make_task("one")], [], SETTINGS,
        Schedule(events=[saved]), now=NOW,
    )
    assert sum((e.end - e.start).seconds // 60 for e in result.events) == 60


def test_confirmation_rejects_stale_plan_over_daily_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    old_task = make_task("old", target=300)
    saved = Schedule(events=[study("old-event", "old", minutes=300)])
    storage.save_tasks([old_task])
    storage.save_schedule(saved)
    storage.save_settings(SETTINGS)
    new_task = make_task("new")
    operation = {
        "type": "add_task", "task": new_task.model_dump(mode="json"),
        "events": [study(
            "new-event", "new", NOW + timedelta(hours=6), 120
        ).model_dump(mode="json")],
    }
    with pytest.raises(ValueError, match="общий дневной лимит"):
        service.apply_operation(operation)
    assert storage.load_tasks() == [old_task]
    assert storage.load_schedule() == saved


def test_confirmation_rejects_task_limit_and_other_task_blocks(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    old_task = make_task("old")
    storage.save_tasks([old_task])
    storage.save_settings(SETTINGS)
    new_task = make_task("new")
    base = {"type": "add_task", "task": new_task.model_dump(mode="json")}
    too_much = [study("a", "new", minutes=90), study(
        "b", "new", NOW + timedelta(hours=2), 60
    )]
    with pytest.raises(ValueError, match="дневной лимит задания"):
        service.apply_operation({
            **base, "events": [e.model_dump(mode="json") for e in too_much]
        })
    with pytest.raises(ValueError, match="другого задания"):
        service.apply_operation({
            **base, "events": [study("old-event", "old").model_dump(mode="json")]
        })
    assert storage.load_tasks() == [old_task]
    assert storage.load_schedule().events == []


def test_duplicate_ids_rejected_without_merging_similar_titles():
    with pytest.raises(ValueError, match="идентификатор"):
        generate_schedule([make_task("same"), make_task("same")], [], SETTINGS,
                          now=NOW)
    result = generate_schedule(
        [make_task("one"), make_task("two")], [], SETTINGS, now=NOW
    )
    assert {event.task_id for event in result.events} == {"one", "two"}
