import json
from datetime import datetime
from pathlib import Path

import pytest

from backend import storage
from backend.models import (
    CalendarEvent,
    EventType,
    Priority,
    RecurringClass,
    Schedule,
    Task,
    UserSettings,
)


def test_save_and_load_tasks(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    task = Task(
        id="task-1",
        title="Лабораторная работа",
        subject="Python",
        description="Реализовать приложение",
        deadline=datetime(2026, 12, 5, 18),
        daily_study_target_minutes=120,
        difficulty=3,
        priority=Priority.HIGH,
    )

    storage.save_tasks([task])

    assert storage.load_tasks() == [task]


def test_save_and_load_schedule(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    schedule = Schedule(
        events=[
            CalendarEvent(
                id="event-1",
                task_id="task-1",
                title="Лабораторная работа",
                start=datetime(2026, 12, 1, 9),
                end=datetime(2026, 12, 1, 10, 30),
                type=EventType.STUDY,
            )
        ],
        unallocated_minutes=30,
        is_feasible=False,
        warnings=["Часть работы не распределена"],
    )

    storage.save_schedule(schedule)

    assert storage.load_schedule() == schedule


def test_save_and_load_recurring_classes(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    classes = [
        RecurringClass(
            id="class-1",
            title="Математический анализ",
            day_of_week=1,
            start_time="09:00",
            end_time="10:30",
            location="Аудитория 12",
        )
    ]

    storage.save_recurring_classes(classes)

    assert storage.load_recurring_classes() == classes


def test_save_and_load_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    settings = UserSettings(
        daily_study_minutes=240,
        daily_start_time="08:30",
        daily_end_time="20:00",
    )

    storage.save_settings(settings)

    assert storage.load_settings() == settings


def test_missing_files_return_empty_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

    assert storage.load_tasks() == []
    assert storage.load_schedule() == Schedule()
    assert storage.load_recurring_classes() == []
    assert storage.load_settings() is None


def test_load_invalid_json(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    (tmp_path / "tasks.json").write_text("{invalid json", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid JSON"):
        storage.load_tasks()


def test_load_invalid_data(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    (tmp_path / "tasks.json").write_text(
        json.dumps([{"id": "task-1"}]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Invalid data"):
        storage.load_tasks()


def test_save_creates_missing_data_directory(tmp_path, monkeypatch):
    data_dir = tmp_path / "new" / "data"
    monkeypatch.setattr(storage, "DATA_DIR", data_dir)
    schedule = Schedule(warnings=["Проверка"])

    storage.save_schedule(schedule)

    target = data_dir / "schedule.json"
    assert target.read_text(encoding="utf-8") == json.dumps(
        schedule.model_dump(mode="json"), ensure_ascii=False, indent=4
    )
    assert list(data_dir.iterdir()) == [target]


def test_save_replaces_existing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    target = tmp_path / "schedule.json"
    storage.save_schedule(Schedule())
    updated = Schedule(unallocated_minutes=15, is_feasible=False)

    storage.save_schedule(updated)

    assert storage.load_schedule() == updated
    assert list(tmp_path.iterdir()) == [target]


def test_serialization_failure_preserves_existing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    target = tmp_path / "schedule.json"
    target.write_text('{"previous": true}', encoding="utf-8")
    monkeypatch.setattr(
        Schedule, "model_dump", lambda *args, **kwargs: {"bad": object()}
    )

    with pytest.raises(TypeError):
        storage.save_schedule(Schedule())

    assert target.read_text(encoding="utf-8") == '{"previous": true}'
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("existing", [False, True])
def test_write_failure_cleans_temporary_file(tmp_path, monkeypatch, existing):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    target = tmp_path / "schedule.json"
    if existing:
        target.write_text('{"previous": true}', encoding="utf-8")

    def fail_dump(data, file, **kwargs):
        file.write('{"partial":')
        raise OSError("write failed")

    monkeypatch.setattr(storage.json, "dump", fail_dump)

    with pytest.raises(OSError, match="write failed"):
        storage.save_schedule(Schedule())

    if existing:
        assert target.read_text(encoding="utf-8") == '{"previous": true}'
    assert set(tmp_path.iterdir()) == ({target} if existing else set())


def test_replace_failure_preserves_existing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    target = tmp_path / "schedule.json"
    target.write_text('{"previous": true}', encoding="utf-8")

    def fail_replace(temporary, destination):
        assert temporary.parent == target.parent
        assert destination == target
        raise OSError("replace failed")

    monkeypatch.setattr(Path, "replace", fail_replace)

    with pytest.raises(OSError, match="replace failed"):
        storage.save_schedule(Schedule())

    assert target.read_text(encoding="utf-8") == '{"previous": true}'
    assert list(tmp_path.iterdir()) == [target]
