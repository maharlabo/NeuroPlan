from datetime import datetime

import pytest

from backend.agents.scheduler import generate_schedule
from backend.models import (
    CalendarEvent,
    EventType,
    RecurringClass,
    Schedule,
    Task,
    TaskStatus,
    UserSettings,
)


def _task(task_id="task-1", target=120, deadline="2026-12-02T18:00:00"):
    return Task(
        id=task_id,
        title="Лабораторная работа",
        subject="Python",
        deadline=deadline,
        daily_study_target_minutes=target,
    )


def _settings(start="09:00", end="13:00", daily_minutes=240):
    return UserSettings(
        daily_study_minutes=daily_minutes,
        daily_start_time=start,
        daily_end_time=end,
        daily_commute_minutes=0,
        daily_rest_minutes=0,
    )


def test_generate_schedule_places_requested_study_time():
    schedule = generate_schedule(
        tasks=[_task()],
        recurring_classes=[],
        settings=_settings(),
        now=datetime(2026, 12, 1, 8),
    )

    assert len(schedule.events) == 1
    event = schedule.events[0]
    assert event.start == datetime(2026, 12, 1, 9)
    assert event.end == datetime(2026, 12, 1, 11)
    assert schedule.unallocated_minutes == 0


def test_insufficient_time_is_reported_as_unallocated():
    schedule = generate_schedule(
        tasks=[_task(target=120)],
        recurring_classes=[],
        settings=_settings(end="10:00", daily_minutes=60),
        now=datetime(2026, 12, 1, 8),
    )

    assert len(schedule.events) == 1
    duration = (
        schedule.events[0].end - schedule.events[0].start
    ).seconds // 60
    assert duration == 60
    assert schedule.unallocated_minutes == 60
    assert not schedule.is_feasible


def test_existing_events_are_respected_without_overlapping_new_events():
    existing = Schedule(
        events=[
            CalendarEvent(
                id="personal-1",
                title="Встреча",
                start=datetime(2026, 12, 1, 10),
                end=datetime(2026, 12, 1, 11),
                type=EventType.PERSONAL,
            )
        ]
    )

    schedule = generate_schedule(
        tasks=[_task()],
        recurring_classes=[],
        settings=_settings(),
        existing_schedule=existing,
        now=datetime(2026, 12, 1, 8),
    )

    assert len(schedule.events) == 2
    assert schedule.events[0].start == datetime(2026, 12, 1, 9)
    assert schedule.events[0].end <= existing.events[0].start
    assert schedule.events[1].start >= existing.events[0].end


def test_completed_task_is_skipped():
    task = _task(target=60)
    task.status = TaskStatus.COMPLETED

    schedule = generate_schedule(
        tasks=[task],
        recurring_classes=[],
        settings=_settings(),
        now=datetime(2026, 12, 1, 8),
    )

    assert schedule.events == []
    assert schedule.unallocated_minutes == 0


def test_no_free_time_reports_unallocated_target():
    existing = Schedule(
        events=[
            CalendarEvent(
                id="personal-1",
                title="Занято",
                start=datetime(2026, 12, 1, 9),
                end=datetime(2026, 12, 1, 13),
                type=EventType.PERSONAL,
            )
        ]
    )

    schedule = generate_schedule(
        tasks=[_task(target=60)],
        recurring_classes=[],
        settings=_settings(),
        existing_schedule=existing,
        now=datetime(2026, 12, 1, 8),
    )

    assert schedule.events == []
    assert schedule.unallocated_minutes == 60


def test_scheduler_does_not_use_gaps_between_university_classes():
    classes = [
        RecurringClass(
            id=f"class-{index}",
            title=f"Пара {index}",
            day_of_week=2,
            start_time=start,
            end_time=end,
        )
        for index, (start, end) in enumerate(
            [
                ("10:45", "12:15"),
                ("13:00", "14:30"),
                ("14:45", "16:15"),
                ("16:30", "18:00"),
            ],
            start=1,
        )
    ]
    settings = UserSettings(
        daily_study_minutes=360,
        daily_start_time="12:15",
        daily_end_time="17:59",
        daily_commute_minutes=90,
        daily_rest_minutes=0,
    )

    schedule = generate_schedule(
        tasks=[_task(deadline="2026-12-03T23:59:00")],
        recurring_classes=classes,
        settings=settings,
        now=datetime(2026, 12, 2, 8),
    )

    assert schedule.events == []


def test_scheduler_starts_after_last_class_and_rest_period():
    classes = [
        RecurringClass(
            id=f"class-{index}",
            title=f"Пара {index}",
            day_of_week=2,
            start_time=start,
            end_time=end,
        )
        for index, (start, end) in enumerate(
            [
                ("10:45", "12:15"),
                ("13:00", "14:30"),
                ("14:45", "16:15"),
                ("16:30", "18:00"),
            ],
            start=1,
        )
    ]
    settings = UserSettings(
        daily_study_minutes=360,
        daily_start_time="12:00",
        daily_end_time="23:59",
        daily_commute_minutes=90,
        daily_rest_minutes=120,
    )

    schedule = generate_schedule(
        tasks=[_task(target=60, deadline="2026-12-03T23:59:00")],
        recurring_classes=classes,
        settings=settings,
        now=datetime(2026, 12, 2, 8),
    )

    assert len(schedule.events) == 1
    assert schedule.events[0].start == datetime(2026, 12, 2, 20)


@pytest.mark.parametrize(
    ("seconds", "expected_start"),
    [
        (0, datetime(2026, 12, 1, 8, 0)),
        (30, datetime(2026, 12, 1, 8, 1)),
        (59, datetime(2026, 12, 1, 8, 1)),
    ],
)
def test_schedule_never_starts_before_current_minute(seconds, expected_start):
    schedule = generate_schedule(
        tasks=[_task()],
        recurring_classes=[],
        settings=_settings(start="08:00"),
        now=datetime(2026, 12, 1, 8, 0, seconds),
    )

    assert schedule.events[0].start == expected_start
