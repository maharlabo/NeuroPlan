from datetime import datetime

import pytest

from backend import service, storage
from backend.models import (
    CalendarEvent,
    EventType,
    Schedule,
    Task,
    UserSettings,
)


def make_task(task_id):
    return Task(
        id=task_id,
        title=f"Задание {task_id}",
        subject="Python",
        deadline=datetime(2026, 12, 5, 18),
    )


def make_event(task_id, hour):
    return CalendarEvent(
        id=f"event-{task_id}",
        title="Учебный блок",
        task_id=task_id,
        start=datetime(2026, 12, 1, hour),
        end=datetime(2026, 12, 1, hour + 1),
        type=EventType.STUDY,
    )


@pytest.fixture
def saved_data(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    task = make_task("first")
    schedule = Schedule(events=[make_event(task.id, 9)])
    settings = UserSettings(daily_study_minutes=120)
    storage.save_tasks([task])
    storage.save_schedule(schedule)
    storage.save_settings(settings)
    return task, schedule, settings


def add_second_task():
    task = make_task("second")
    service.apply_operation(
        {
            "type": "add_task",
            "task": task.model_dump(mode="json"),
            "events": [make_event(task.id, 11).model_dump(mode="json")],
            "settings": UserSettings(daily_study_minutes=180).model_dump(
                mode="json"
            ),
        }
    )


@pytest.mark.parametrize("operation", ["delete", "add"])
def test_schedule_read_failure_does_not_write_tasks(
    saved_data, monkeypatch, operation
):
    task, schedule, settings = saved_data

    def fail_read():
        raise OSError("schedule read failed")

    monkeypatch.setattr(service, "load_schedule", fail_read)

    with pytest.raises(OSError, match="schedule read failed"):
        if operation == "delete":
            service.delete_task(task.id)
        else:
            add_second_task()

    assert storage.load_tasks() == [task]
    assert storage.load_schedule() == schedule
    assert storage.load_settings() == settings


@pytest.mark.parametrize("operation", ["delete", "add"])
def test_second_save_failure_restores_tasks(
    saved_data, monkeypatch, operation
):
    task, schedule, settings = saved_data

    def fail_save(_schedule):
        raise OSError("schedule save failed")

    monkeypatch.setattr(service, "save_schedule", fail_save)

    with pytest.raises(OSError, match="schedule save failed"):
        if operation == "delete":
            service.delete_task(task.id)
        else:
            add_second_task()

    assert storage.load_tasks() == [task]
    assert storage.load_schedule() == schedule
    assert storage.load_settings() == settings


def test_settings_save_failure_restores_tasks_and_schedule(
    saved_data, monkeypatch
):
    task, schedule, settings = saved_data

    def fail_save(_settings):
        raise OSError("settings save failed")

    monkeypatch.setattr(service, "save_settings", fail_save)

    with pytest.raises(OSError, match="settings save failed"):
        add_second_task()

    assert storage.load_tasks() == [task]
    assert storage.load_schedule() == schedule
    assert storage.load_settings() == settings


def test_failed_restore_reports_incomplete_recovery(saved_data, monkeypatch):
    task, schedule, _settings = saved_data
    save_tasks = service.save_tasks
    calls = 0

    def fail_restore(tasks):
        nonlocal calls
        calls += 1
        if calls > 1:
            raise OSError("restore failed")
        save_tasks(tasks)

    def fail_schedule(_schedule):
        raise OSError("schedule save failed")

    monkeypatch.setattr(service, "save_tasks", fail_restore)
    monkeypatch.setattr(service, "save_schedule", fail_schedule)

    with pytest.raises(RuntimeError, match="Не удалось восстановить"):
        service.delete_task(task.id)

    assert storage.load_tasks() == []
    assert storage.load_schedule() == schedule
