from datetime import datetime

from backend.agents.scheduler import generate_schedule
from backend.models import Availability, Priority, Task


def test_generate_schedule():
    task = Task(
        id="1",
        title="Лабораторная работа",
        subject="Python",
        description="Реализовать приложение",
        deadline="2026-12-01T18:00:00",
        estimated_duration=120,
        difficulty=3,
        priority=Priority.HIGH,
    )

    availability = [
        Availability(
            day_of_week=1,
            start_time="09:00",
            end_time="13:00",
        )
    ]

    schedule = generate_schedule(
        tasks=[task],
        availability=availability,
        now=datetime(2026, 12, 1, 8, 0),
    )

    assert len(schedule.events) == 2

    total_duration = sum(
        int((event.end - event.start).total_seconds() // 60)
        for event in schedule.events
    )

    assert total_duration == 120

    assert schedule.events[0].start == datetime(2026, 12, 1, 9, 0)
    assert schedule.events[0].end == datetime(2026, 12, 1, 10, 30)

    assert schedule.events[1].start == datetime(2026, 12, 1, 10, 45)


def test_insufficient_time():
    task = Task(
        id="2",
        title="Большая лабораторная",
        subject="Python",
        description="Большое задание",
        deadline="2026-12-01T18:00:00",
        estimated_duration=120,
        difficulty=4,
        priority=Priority.HIGH,
    )

    availability = [
        Availability(
            day_of_week=1,
            start_time="09:00",
            end_time="10:00",
        )
    ]

    schedule = generate_schedule(
        tasks=[task],
        availability=availability,
        now=datetime(2026, 12, 1, 8, 0),
    )

    assert len(schedule.events) == 1

    duration = (
        schedule.events[0].end - schedule.events[0].start
    ).total_seconds() // 60

    assert duration == 60


def test_overlapping_availability():
    task = Task(
        id="3",
        title="Тестовое задание",
        subject="Python",
        description="Проверка интервалов",
        deadline="2026-12-01T18:00:00",
        estimated_duration=120,
        difficulty=2,
        priority=Priority.MEDIUM,
    )

    availability = [
        Availability(
            day_of_week=1,
            start_time="09:00",
            end_time="11:00",
        ),
        Availability(
            day_of_week=1,
            start_time="10:00",
            end_time="12:00",
        ),
    ]

    schedule = generate_schedule(
        tasks=[task],
        availability=availability,
        now=datetime(2026, 12, 1, 8, 0),
    )

    assert len(schedule.events) == 2

    assert schedule.events[0].start == datetime(2026, 12, 1, 9, 0)
    assert schedule.events[1].start == datetime(2026, 12, 1, 10, 45)


def test_completed_task_is_skipped():
    task = Task(
        id="4",
        title="Выполненное задание",
        subject="Python",
        description="Уже выполнено",
        deadline="2026-12-01T18:00:00",
        estimated_duration=60,
        difficulty=2,
        priority=Priority.LOW,
        is_completed=True,
    )

    availability = [
        Availability(
            day_of_week=1,
            start_time="09:00",
            end_time="13:00",
        )
    ]

    schedule = generate_schedule(
        tasks=[task],
        availability=availability,
        now=datetime(2026, 12, 1, 8, 0),
    )

    assert len(schedule.events) == 0


def test_no_availability():
    task = Task(
        id="5",
        title="Задание",
        subject="Python",
        description="Тест",
        deadline="2026-12-01T18:00:00",
        estimated_duration=60,
        difficulty=2,
        priority=Priority.MEDIUM,
    )

    schedule = generate_schedule(
        tasks=[task],
        availability=[],
        now=datetime(2026, 12, 1, 8, 0),
    )

    assert len(schedule.events) == 0
