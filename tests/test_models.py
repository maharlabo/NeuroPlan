from datetime import datetime

import pytest
from pydantic import ValidationError

from backend.models import (
    Availability,
    Schedule,
    ScheduleEvent,
    Task,
)


def test_task_creation():
    task = Task(
        id="1",
        title="Лабораторная работа",
        subject="Python",
        description="Реализовать приложение",
        deadline="2026-12-05T18:00:00",
    )

    assert task.id == "1"
    assert task.title == "Лабораторная работа"
    assert task.estimated_duration is None
    assert task.difficulty is None
    assert task.priority is None
    assert task.is_completed is False


@pytest.mark.parametrize(
    "field",
    ["id", "title", "subject", "description"],
)
def test_task_empty_text(field):
    data = {
        "id": "1",
        "title": "Test",
        "subject": "Python",
        "description": "Test description",
        "deadline": "2026-12-05T18:00:00",
    }

    data[field] = "   "

    with pytest.raises(ValidationError):
        Task(**data)


def test_task_invalid_duration():
    with pytest.raises(ValidationError):
        Task(
            id="1",
            title="Test",
            subject="Python",
            description="Test",
            deadline="2026-12-05T18:00:00",
            estimated_duration=0,
        )


@pytest.mark.parametrize("difficulty", [0, 6])
def test_task_invalid_difficulty(difficulty):
    with pytest.raises(ValidationError):
        Task(
            id="1",
            title="Test",
            subject="Python",
            description="Test",
            deadline="2026-12-05T18:00:00",
            difficulty=difficulty,
        )


def test_task_invalid_priority():
    with pytest.raises(ValidationError):
        Task(
            id="1",
            title="Test",
            subject="Python",
            description="Test",
            deadline="2026-12-05T18:00:00",
            priority="urgent",
        )


def test_task_completion():
    task = Task(
        id="1",
        title="Test",
        subject="Python",
        description="Test",
        deadline="2026-12-05T18:00:00",
        is_completed=True,
    )

    assert task.is_completed is True


def test_availability_creation():
    availability = Availability(
        day_of_week=1,
        start_time="09:00",
        end_time="13:00",
    )

    assert availability.day_of_week == 1
    assert availability.start_time == "09:00"
    assert availability.end_time == "13:00"


@pytest.mark.parametrize("day", [-1, 7])
def test_availability_invalid_day(day):
    with pytest.raises(ValidationError):
        Availability(
            day_of_week=day,
            start_time="09:00",
            end_time="13:00",
        )


@pytest.mark.parametrize(
    "value",
    ["9:00", "25:00", "invalid", "09:00:00"],
)
def test_availability_invalid_time(value):
    with pytest.raises(ValidationError):
        Availability(
            day_of_week=1,
            start_time=value,
            end_time="13:00",
        )


def test_availability_invalid_interval():
    with pytest.raises(ValidationError):
        Availability(
            day_of_week=1,
            start_time="13:00",
            end_time="09:00",
        )


def test_schedule_event_creation():
    event = ScheduleEvent(
        task_id="1",
        title="Лабораторная работа",
        start=datetime(2026, 12, 1, 9, 0),
        end=datetime(2026, 12, 1, 10, 0),
    )

    assert event.task_id == "1"
    assert event.start < event.end


def test_schedule_event_invalid_interval():
    with pytest.raises(ValidationError):
        ScheduleEvent(
            task_id="1",
            title="Test",
            start=datetime(2026, 12, 1, 10, 0),
            end=datetime(2026, 12, 1, 9, 0),
        )


def test_schedule_default_values():
    schedule = Schedule()

    assert schedule.events == []
    assert isinstance(schedule.generated_at, datetime)


def test_schedule_with_events():
    event = ScheduleEvent(
        task_id="1",
        title="Test",
        start=datetime(2026, 12, 1, 9, 0),
        end=datetime(2026, 12, 1, 10, 0),
    )

    schedule = Schedule(events=[event])

    assert len(schedule.events) == 1
    assert schedule.events[0] == event
