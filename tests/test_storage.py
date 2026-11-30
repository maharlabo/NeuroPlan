import json
from datetime import datetime

import pytest

from backend import storage
from backend.models import (
    Availability,
    Priority,
    Schedule,
    ScheduleEvent,
    Task,
)


def test_save_and_load_tasks(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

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

    storage.save_tasks([task])

    loaded_tasks = storage.load_tasks()

    assert len(loaded_tasks) == 1
    assert loaded_tasks[0] == task


def test_save_and_load_availability(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

    availability = [
        Availability(
            day_of_week=1,
            start_time="09:00",
            end_time="13:00",
        )
    ]

    storage.save_availability(availability)

    loaded_availability = storage.load_availability()

    assert loaded_availability == availability


def test_save_and_load_schedule(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="1",
                title="Лабораторная работа",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 10, 30),
            )
        ]
    )

    storage.save_schedule(schedule)

    loaded_schedule = storage.load_schedule()

    assert loaded_schedule.events == schedule.events


def test_load_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

    with pytest.raises(FileNotFoundError):
        storage.load_tasks()


def test_load_invalid_json(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

    file_path = tmp_path / "tasks.json"
    file_path.write_text("{invalid json", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid JSON"):
        storage.load_tasks()


def test_load_invalid_data(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

    file_path = tmp_path / "tasks.json"
    file_path.write_text(
        json.dumps([{"id": "1"}]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Invalid data"):
        storage.load_tasks()
