from collections import defaultdict
from datetime import datetime

from backend.agents.scheduler import generate_schedule
from backend.models import (
    RecurringClass,
    Schedule,
    Task,
    UserSettings,
)


def make_settings():
    return UserSettings(
        daily_study_minutes=360,
        daily_start_time="08:00",
        daily_end_time="22:00",
        daily_commute_minutes=0,
        daily_rest_minutes=0,
    )


def minutes_by_day(schedule):
    result = defaultdict(int)

    for event in schedule.events:
        result[event.start.date()] += int(
            (event.end - event.start).total_seconds() // 60
        )

    return result


def test_three_hours_are_planned_on_every_day_before_event():
    task = Task(
        id="task-1",
        title="Контрольная",
        subject="Математика",
        deadline=datetime(2026, 12, 5, 23, 59),
        daily_study_target_minutes=180,
    )

    schedule = generate_schedule(
        tasks=[task],
        recurring_classes=[],
        settings=make_settings(),
        now=datetime(2026, 12, 2, 8, 0),
    )

    by_day = minutes_by_day(schedule)

    assert by_day == {
        datetime(2026, 12, 2).date(): 180,
        datetime(2026, 12, 3).date(): 180,
        datetime(2026, 12, 4).date(): 180,
    }
    assert schedule.unallocated_minutes == 0
    assert schedule.is_feasible is True
    assert all(
        event.start.date() != datetime(2026, 12, 5).date()
        for event in schedule.events
    )


def test_shortage_does_not_exceed_target_on_other_days():
    task = Task(
        id="task-2",
        title="Контрольная",
        subject="Python",
        deadline=datetime(2026, 12, 5, 23, 59),
        daily_study_target_minutes=180,
    )
    long_class = RecurringClass(
        id="class-1",
        title="Университет",
        day_of_week=2,
        start_time="08:00",
        end_time="20:00",
    )

    schedule = generate_schedule(
        tasks=[task],
        recurring_classes=[long_class],
        settings=make_settings(),
        now=datetime(2026, 12, 2, 8, 0),
    )

    by_day = minutes_by_day(schedule)

    assert by_day[datetime(2026, 12, 2).date()] == 120
    assert by_day[datetime(2026, 12, 3).date()] == 180
    assert by_day[datetime(2026, 12, 4).date()] == 180
    assert schedule.unallocated_minutes == 60
    assert not schedule.is_feasible
    assert any("02.12.2026" in warning for warning in schedule.warnings)


def test_global_daily_limit_applies_to_multiple_tasks():
    tasks = [
        Task(
            id=f"task-{index}",
            title=f"Задание {index}",
            subject="Python",
            deadline=datetime(2026, 12, 3, 23, 59),
            daily_study_target_minutes=240,
        )
        for index in range(2)
    ]

    schedule = generate_schedule(
        tasks=tasks,
        recurring_classes=[],
        settings=make_settings(),
        now=datetime(2026, 12, 2, 8, 0),
    )

    total_minutes = sum(minutes_by_day(schedule).values())

    assert total_minutes == 360
    assert schedule.unallocated_minutes == 120
    assert schedule.is_feasible is False


def test_existing_study_events_count_toward_task_daily_target():
    task = Task(
        id="task-3",
        title="Подготовка",
        subject="Алгебра",
        deadline=datetime(2026, 12, 4, 23, 59),
        daily_study_target_minutes=180,
    )
    existing = Schedule(
        events=[
            {
                "id": "existing",
                "title": "Уже запланировано",
                "start": datetime(2026, 12, 2, 8, 0),
                "end": datetime(2026, 12, 2, 9, 0),
                "type": "study",
                "task_id": "task-3",
            }
        ]
    )

    schedule = generate_schedule(
        tasks=[task],
        recurring_classes=[],
        settings=make_settings(),
        existing_schedule=existing,
        now=datetime(2026, 12, 2, 8, 0),
    )

    by_day = minutes_by_day(schedule)

    assert by_day[datetime(2026, 12, 2).date()] == 120
    assert by_day[datetime(2026, 12, 3).date()] == 180
    assert schedule.unallocated_minutes == 0


def test_legacy_estimated_duration_is_ignored_and_daily_value_migrates():
    task = Task.model_validate({
        "id": "legacy",
        "title": "Старое задание",
        "subject": "Python",
        "deadline": "2026-12-05T23:59:00",
        "estimated_duration": 240,
        "daily_study_limit_minutes": 120,
    })

    saved_data = task.model_dump()

    assert "estimated_duration" not in saved_data
    assert "daily_study_limit_minutes" not in saved_data
    assert saved_data["daily_study_target_minutes"] == 120


def test_task_without_daily_target_is_not_given_an_estimated_duration():
    task = Task(
        id="task-4",
        title="Задание без нагрузки",
        subject="Python",
        deadline=datetime(2026, 12, 5, 23, 59),
    )

    schedule = generate_schedule(
        tasks=[task],
        recurring_classes=[],
        settings=make_settings(),
        now=datetime(2026, 12, 2, 8, 0),
    )

    assert schedule.events == []
    assert schedule.warnings
    assert "не указана желаемая дневная нагрузка" in schedule.warnings[0]

def test_legacy_free_time_setting_is_ignored():
    settings = UserSettings.model_validate({
        "daily_free_time_minutes": 180,
        "daily_study_minutes": 360,
        "daily_start_time": "12:00",
        "daily_end_time": "23:59",
    })

    saved_settings = settings.model_dump()

    assert "daily_free_time_minutes" not in saved_settings
    assert settings.daily_study_minutes == 360

