from datetime import datetime

import pytest
from pydantic import ValidationError

from backend.models import (
    Availability,
    CalendarEvent,
    EventType,
    Schedule,
    Task,
    TaskStatus,
)


def test_task_creation_and_defaults():
    task = Task(
        id="1", title="Лабораторная работа", subject="Python",
        description="Реализовать приложение",
        deadline="2026-12-05T18:00:00",
    )
    assert task.id == "1"
    assert task.difficulty is None
    assert task.daily_study_target_minutes is None
    assert task.priority is None
    assert task.is_completed is False


@pytest.mark.parametrize("field", ["id", "title", "subject"])
def test_task_rejects_empty_required_text(field):
    data = {
        "id": "1", "title": "Test", "subject": "Python",
        "deadline": "2026-12-05T18:00:00",
    }
    data[field] = "  "
    with pytest.raises(ValidationError):
        Task(**data)


def test_task_rejects_nonpositive_daily_target():
    with pytest.raises(ValidationError):
        Task(
            id="1", title="Test", subject="Python",
            deadline="2026-12-05T18:00:00",
            daily_study_target_minutes=0,
        )


@pytest.mark.parametrize("difficulty", [0, 6])
def test_task_rejects_invalid_difficulty(difficulty):
    with pytest.raises(ValidationError):
        Task(
            id="1", title="Test", subject="Python",
            deadline="2026-12-05T18:00:00", difficulty=difficulty,
        )


def test_task_rejects_invalid_priority():
    with pytest.raises(ValidationError):
        Task(
            id="1", title="Test", subject="Python",
            deadline="2026-12-05T18:00:00", priority="urgent",
        )


def test_task_completion_uses_status():
    task = Task(
        id="1", title="Test", subject="Python",
        deadline="2026-12-05T18:00:00", status=TaskStatus.COMPLETED,
    )
    assert task.is_completed


def test_availability_validation():
    value = Availability(day_of_week=1, start_time="09:00", end_time="13:00")
    assert (value.day_of_week, value.start_time, value.end_time) == (
        1,
        "09:00",
        "13:00",
    )
    with pytest.raises(ValidationError):
        Availability(day_of_week=7, start_time="09:00", end_time="13:00")
    with pytest.raises(ValidationError):
        Availability(day_of_week=1, start_time="13:00", end_time="09:00")
    with pytest.raises(ValidationError):
        Availability(day_of_week=1, start_time="09:00:00", end_time="13:00")


def test_calendar_event_validates_interval():
    event = CalendarEvent(
        id="e1", title="Лекция", start=datetime(2026, 12, 1, 9),
        end=datetime(2026, 12, 1, 10), type=EventType.UNIVERSITY,
    )
    assert event.start < event.end
    with pytest.raises(ValidationError):
        CalendarEvent(
            id="e2", title="Ошибка", start=datetime(2026, 12, 1, 10),
            end=datetime(2026, 12, 1, 9), type=EventType.OTHER,
        )


def test_schedule_defaults_and_events():
    empty = Schedule()
    assert empty.events == []
    event = CalendarEvent(
        id="e1", title="Учёба", start=datetime(2026, 12, 1, 9),
        end=datetime(2026, 12, 1, 10), type=EventType.STUDY,
    )
    assert Schedule(events=[event]).events == [event]
