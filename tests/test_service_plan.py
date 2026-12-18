from datetime import datetime

from backend import service, storage
from backend.models import EventType, Task


def test_confirmed_task_operation_persists_task_and_study_events(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    task = Task(
        id="plan-task", title="Подготовка", subject="Python",
        deadline=datetime(2026, 12, 5, 18),
        daily_study_target_minutes=60,
    )
    event = {
        "id": "study-1", "title": "Подготовка по Python",
        "start": "2026-12-02T09:00:00",
        "end": "2026-12-02T10:00:00",
        "type": EventType.STUDY.value, "task_id": task.id,
    }

    service.apply_operation({
        "type": "add_task",
        "task": task.model_dump(mode="json"),
        "events": [event],
    })

    assert service.get_tasks() == [task]
    saved = service.get_schedule()
    assert len(saved.events) == 1
    assert saved.events[0].task_id == task.id
    assert saved.events[0].type == EventType.STUDY


def test_process_message_returns_assistant_response(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(
        service,
        "run_assistant",
        lambda **_: {"response": "Ответ на вопрос", "mode": "conversation"},
    )
    result = service.process_message("Какие задания?")
    assert result["response"] == "Ответ на вопрос"
