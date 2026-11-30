from datetime import datetime

from backend import graph
from backend.graph import run_planner
from backend.models import Availability, Priority, Task


def test_run_planner():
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

    availability = [
        Availability(
            day_of_week=1,
            start_time="09:00",
            end_time="13:00",
        )
    ]

    result = run_planner(
        tasks=[task],
        availability=availability,
        now=datetime(2026, 12, 1, 8, 0),
    )

    schedule = result["schedule"]
    review = result["review"]

    print("\nСформированное расписание:")

    for event in schedule.events:
        print(f"{event.title}: {event.start} - {event.end}")

    print("\nРезультат проверки:")
    print(review.model_dump_json(indent=4))

    assert schedule is not None
    assert len(schedule.events) == 2

    assert review is not None
    assert isinstance(review.is_valid, bool)


def test_analyzer_is_skipped_for_analyzed_task(monkeypatch):

    def fake_analyze_task(task):
        raise AssertionError("Analyzer should not be called")

    monkeypatch.setattr(
        graph,
        "analyze_task",
        fake_analyze_task,
    )

    task = Task(
        id="2",
        title="Тестовое задание",
        subject="Python",
        description="Тест",
        deadline="2026-12-05T18:00:00",
        estimated_duration=60,
        difficulty=2,
        priority=Priority.MEDIUM,
    )

    state = {
        "tasks": [task],
        "availability": [],
        "now": datetime(2026, 12, 1, 8, 0),
        "schedule": None,
        "review": None,
    }

    result = graph.analyze_tasks_node(state)

    assert result["tasks"][0] == task


def test_analyzer_is_called_for_unanalyzed_task(monkeypatch):

    def fake_analyze_task(task):
        task.difficulty = 3
        task.estimated_duration = 90
        task.priority = Priority.HIGH
        return task

    monkeypatch.setattr(
        graph,
        "analyze_task",
        fake_analyze_task,
    )

    task = Task(
        id="3",
        title="Новое задание",
        subject="Python",
        description="Тест",
        deadline="2026-12-05T18:00:00",
    )

    state = {
        "tasks": [task],
        "availability": [],
        "now": datetime(2026, 12, 1, 8, 0),
        "schedule": None,
        "review": None,
    }

    result = graph.analyze_tasks_node(state)

    analyzed_task = result["tasks"][0]

    assert analyzed_task.difficulty == 3
    assert analyzed_task.estimated_duration == 90
    assert analyzed_task.priority == Priority.HIGH

    # Исходный объект не должен измениться.
    assert task.difficulty is None
