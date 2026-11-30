from datetime import datetime, timedelta

from backend import storage
from backend.agents import reviewer
from backend.models import Availability, Priority, Task
from backend.service import generate_plan


def test_full_planning_workflow(tmp_path, monkeypatch):
    # Используем временную папку вместо настоящих JSON-файлов.
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)

    # Создаём задание.
    now = datetime.now().replace(second=0, microsecond=0)

    task = Task(
        id="1",
        title="Лабораторная работа",
        subject="Python",
        description="Реализовать приложение",
        deadline=now + timedelta(days=2),
        estimated_duration=60,
        difficulty=3,
        priority=Priority.HIGH,
    )

    # Указываем доступное время на каждый день недели.
    availability = [
        Availability(
            day_of_week=day,
            start_time="00:00",
            end_time="23:59",
        )
        for day in range(7)
    ]

    storage.save_tasks([task])
    storage.save_availability(availability)

    # Подменяем LLM Reviewer, чтобы тест не обращался к Ollama.
    class FakeStructuredLLM:
        def invoke(self, prompt):
            return reviewer.ReviewResult(
                is_valid=True,
                summary="Расписание составлено корректно",
                issues=[],
                recommendations=[],
            )

    class FakeLLM:
        def with_structured_output(self, model, method):
            return FakeStructuredLLM()

    monkeypatch.setattr(
        reviewer,
        "ChatOllama",
        lambda **kwargs: FakeLLM(),
    )

    # Запускаем полный процесс планирования.
    schedule, review = generate_plan()

    # Проверяем результат.
    assert len(schedule.events) > 0
    assert review.is_valid is True

    # Проверяем сохранённые данные.
    saved_tasks = storage.load_tasks()
    saved_schedule = storage.load_schedule()

    assert saved_tasks[0].id == task.id
    assert len(saved_schedule.events) == len(schedule.events)

    assert saved_schedule.events[0].task_id == task.id
