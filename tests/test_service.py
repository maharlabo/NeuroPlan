from datetime import datetime

import pytest

from backend import service, storage
from backend.models import CalendarEvent, EventType, Schedule, Task


def make_task(task_id="task-1", title="Test task"):
    return Task(
        id=task_id, title=title, subject="Python",
        deadline=datetime(2026, 12, 5, 18),
    )


def test_add_and_delete_task_and_linked_events(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    task = make_task()
    service.add_task(task)
    service.add_event(CalendarEvent(
        id="event-1", task_id=task.id, title="Учёба",
        start=datetime(2026, 12, 1, 9), end=datetime(2026, 12, 1, 10),
        type=EventType.STUDY,
    ))
    service.delete_task(task.id)
    assert service.get_tasks() == []
    assert service.get_schedule().events == []


def test_update_task_persists_new_value(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    task = make_task()
    service.add_task(task)
    service.update_task(task.model_copy(update={"title": "Updated"}))
    assert service.get_tasks()[0].title == "Updated"


def test_duplicate_and_missing_task_operations_raise(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    task = make_task()
    service.add_task(task)
    with pytest.raises(ValueError, match="already exists"):
        service.add_task(task)
    with pytest.raises(ValueError, match="not found"):
        service.delete_task("missing")
    with pytest.raises(ValueError, match="not found"):
        service.update_task(make_task("missing"))


def test_process_message_uses_current_assistant_service(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    captured = {}

    def fake_run_assistant(**kwargs):
        captured.update(kwargs)
        return {"response": "Найден ответ", "mode": "conversation"}

    monkeypatch.setattr(service, "run_assistant", fake_run_assistant)
    result = service.process_message("Привет")
    assert result["response"] == "Найден ответ"
    assert captured["tasks"] == []
    assert captured["schedule"] == Schedule()
