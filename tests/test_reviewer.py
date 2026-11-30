from datetime import datetime

from backend.agents.reviewer import (
    _check_schedule,
    review_schedule,
)
from backend.models import (
    Priority,
    Schedule,
    ScheduleEvent,
    Task,
)


def test_review_schedule():
    task = Task(
        id="1",
        title="Лабораторная работа",
        subject="Python",
        description="Реализовать приложение",
        deadline="2026-12-05T18:00:00",
        estimated_duration=120,
        difficulty=3,
        priority=Priority.HIGH,
    )

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="1",
                title="Лабораторная работа",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 10, 30),
            ),
            ScheduleEvent(
                task_id="1",
                title="Лабораторная работа",
                start=datetime(2026, 12, 1, 10, 45),
                end=datetime(2026, 12, 1, 11, 15),
            ),
        ]
    )

    result = review_schedule(
        tasks=[task],
        schedule=schedule,
    )

    assert isinstance(result.is_valid, bool)
    assert isinstance(result.summary, str)
    assert isinstance(result.issues, list)
    assert isinstance(result.recommendations, list)


def test_insufficient_scheduled_time():
    task = Task(
        id="2",
        title="Большая лабораторная",
        subject="Python",
        description="Тест",
        deadline="2026-12-05T18:00:00",
        estimated_duration=120,
    )

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="2",
                title="Большая лабораторная",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 10, 0),
            )
        ]
    )

    issues = _check_schedule([task], schedule)

    assert any("60 minutes" in issue for issue in issues)


def test_overlapping_events():
    task = Task(
        id="3",
        title="Задание",
        subject="Python",
        description="Тест",
        deadline="2026-12-05T18:00:00",
        estimated_duration=120,
    )

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="3",
                title="Первое событие",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 12, 0),
            ),
            ScheduleEvent(
                task_id="3",
                title="Второе событие",
                start=datetime(2026, 12, 1, 10, 0),
                end=datetime(2026, 12, 1, 10, 30),
            ),
            ScheduleEvent(
                task_id="3",
                title="Третье событие",
                start=datetime(2026, 12, 1, 11, 0),
                end=datetime(2026, 12, 1, 11, 30),
            ),
        ]
    )

    issues = _check_schedule([task], schedule)

    overlap_issues = [issue for issue in issues if "overlap" in issue]

    assert len(overlap_issues) == 2


def test_event_exceeds_deadline():
    task = Task(
        id="4",
        title="Задание с дедлайном",
        subject="Python",
        description="Тест",
        deadline="2026-12-01T10:00:00",
        estimated_duration=60,
    )

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="4",
                title="Задание с дедлайном",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 10, 30),
            )
        ]
    )

    issues = _check_schedule([task], schedule)

    assert any("exceeds the deadline" in issue for issue in issues)


def test_event_references_nonexistent_task():
    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="unknown",
                title="Неизвестное задание",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 10, 0),
            )
        ]
    )

    issues = _check_schedule([], schedule)

    assert any("nonexistent task" in issue for issue in issues)
