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


def test_scheduler_does_not_use_gaps_between_university_classes():
    from backend.models import RecurringClass, UserSettings

    task = Task(
        id="university-gap-test",
        title="Контрольная",
        subject="ИПР",
        deadline="2026-12-02T23:59:00",
        estimated_duration=60,
        difficulty=3,
        priority=Priority.MEDIUM,
    )

    classes = [
        RecurringClass(
            id="class-1",
            title="Пара 1",
            day_of_week=2,
            start_time="10:45",
            end_time="12:15",
        ),
        RecurringClass(
            id="class-2",
            title="Пара 2",
            day_of_week=2,
            start_time="13:00",
            end_time="14:30",
        ),
        RecurringClass(
            id="class-3",
            title="Пара 3",
            day_of_week=2,
            start_time="14:45",
            end_time="16:15",
        ),
        RecurringClass(
            id="class-4",
            title="Пара 4",
            day_of_week=2,
            start_time="16:30",
            end_time="18:00",
        ),
    ]

    settings = UserSettings(
        daily_study_minutes=360,
        daily_start_time="12:15",
        daily_end_time="17:59",
        daily_commute_minutes=90,
        daily_rest_minutes=0,
    )

    schedule = generate_schedule(
        tasks=[task],
        recurring_classes=classes,
        settings=settings,
        now=datetime(2026, 12, 2, 8, 0),
    )

    assert schedule.events == []


def test_scheduler_starts_after_last_class_and_rest_period():
    from backend.models import RecurringClass, UserSettings

    task = Task(
        id="after-class-test",
        title="Контрольная",
        subject="ИПР",
        deadline="2026-12-02T23:59:00",
        estimated_duration=60,
        difficulty=3,
        priority=Priority.MEDIUM,
    )

    classes = [
        RecurringClass(
            id="class-1",
            title="Пара 1",
            day_of_week=2,
            start_time="10:45",
            end_time="12:15",
        ),
        RecurringClass(
            id="class-2",
            title="Пара 2",
            day_of_week=2,
            start_time="13:00",
            end_time="14:30",
        ),
        RecurringClass(
            id="class-3",
            title="Пара 3",
            day_of_week=2,
            start_time="14:45",
            end_time="16:15",
        ),
        RecurringClass(
            id="class-4",
            title="Пара 4",
            day_of_week=2,
            start_time="16:30",
            end_time="18:00",
        ),
    ]

    settings = UserSettings(
        daily_study_minutes=360,
        daily_start_time="12:00",
        daily_end_time="23:59",
        daily_commute_minutes=90,
        daily_rest_minutes=120,
    )

    schedule = generate_schedule(
        tasks=[task],
        recurring_classes=classes,
        settings=settings,
        now=datetime(2026, 12, 2, 8, 0),
    )

    assert len(schedule.events) == 1
    assert schedule.events[0].start == datetime(2026, 12, 2, 20, 0)
