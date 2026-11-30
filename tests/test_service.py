import pytest

from backend.agents.reviewer import ReviewResult
from backend.models import Priority, Schedule, Task
from backend.service import (
    add_task,
    ask_assistant,
    delete_task,
    generate_plan,
    get_tasks,
    update_task,
)


def test_add_and_delete_task():
    task = Task(
        id="test-1",
        title="Test task",
        subject="Python",
        description="Testing service",
        deadline="2026-12-05T18:00:00",
        estimated_duration=60,
        difficulty=2,
        priority=Priority.MEDIUM,
    )

    add_task(task)

    tasks = get_tasks()

    assert any(item.id == "test-1" for item in tasks)

    delete_task("test-1")

    tasks = get_tasks()

    assert not any(item.id == "test-1" for item in tasks)


def test_generate_plan(monkeypatch):
    from backend import service

    task = Task(
        id="plan-test",
        title="Test plan",
        subject="Python",
        description="Create a test plan",
        deadline="2026-12-05T18:00:00",
        estimated_duration=60,
        difficulty=2,
        priority=Priority.MEDIUM,
    )

    monkeypatch.setattr(service, "load_tasks", lambda: [task])
    monkeypatch.setattr(service, "load_availability", lambda: [])

    expected_schedule = Schedule()
    expected_review = ReviewResult(
        is_valid=True,
        summary="Test passed",
        issues=[],
        recommendations=[],
    )

    monkeypatch.setattr(
        service,
        "run_planner",
        lambda **kwargs: {
            "tasks": kwargs["tasks"],
            "schedule": expected_schedule,
            "review": expected_review,
        },
    )

    monkeypatch.setattr(service, "save_tasks", lambda tasks: None)
    monkeypatch.setattr(service, "save_schedule", lambda schedule: None)

    schedule, review = generate_plan()

    assert schedule == expected_schedule
    assert review == expected_review


def test_ask_assistant(monkeypatch):
    from backend import service

    monkeypatch.setattr(service, "load_tasks", lambda: [])
    monkeypatch.setattr(service, "load_schedule", lambda: Schedule())

    monkeypatch.setattr(
        service,
        "answer_question",
        lambda question, tasks, schedule: "Test answer",
    )

    answer = ask_assistant("What should I do?")

    assert answer == "Test answer"


def test_update_task(monkeypatch):
    from backend import service

    task = Task(
        id="update-1",
        title="Old title",
        subject="Python",
        description="Test",
        deadline="2026-12-05T18:00:00",
        estimated_duration=60,
        difficulty=2,
        priority=Priority.MEDIUM,
    )

    updated_task = task.model_copy(update={"title": "New title"})

    saved_tasks = []

    monkeypatch.setattr(
        service,
        "load_tasks",
        lambda: [task],
    )
    monkeypatch.setattr(
        service,
        "save_tasks",
        lambda tasks: saved_tasks.extend(tasks),
    )
    monkeypatch.setattr(
        service,
        "load_schedule",
        lambda: Schedule(),
    )
    monkeypatch.setattr(
        service,
        "save_schedule",
        lambda schedule: None,
    )

    update_task(updated_task)

    assert saved_tasks[0].title == "New title"


def test_add_duplicate_task(monkeypatch):
    from backend import service

    task = Task(
        id="duplicate-1",
        title="Test",
        subject="Python",
        description="Test",
        deadline="2026-12-05T18:00:00",
        estimated_duration=60,
    )

    monkeypatch.setattr(
        service,
        "load_tasks",
        lambda: [task],
    )

    with pytest.raises(ValueError):
        service.add_task(task)


def test_delete_nonexistent_task(monkeypatch):
    from backend import service

    monkeypatch.setattr(
        service,
        "load_tasks",
        lambda: [],
    )

    with pytest.raises(ValueError):
        service.delete_task("unknown")


def test_update_nonexistent_task(monkeypatch):
    from backend import service

    monkeypatch.setattr(
        service,
        "load_tasks",
        lambda: [],
    )

    with pytest.raises(ValueError):
        service.update_task(
            Task(
                id="unknown",
                title="Test",
                subject="Python",
                description="Test",
                deadline="2026-12-05T18:00:00",
            )
        )
