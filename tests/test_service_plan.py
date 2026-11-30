from datetime import datetime

import backend.service as service
from backend.agents.reviewer import ReviewResult
from backend.models import (
    Availability,
    Priority,
    Schedule,
    ScheduleEvent,
    Task,
)


def test_generate_plan(monkeypatch):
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

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="1",
                title="Лабораторная работа",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 11, 0),
            )
        ]
    )

    review = ReviewResult(
        is_valid=True,
        summary="Расписание составлено успешно",
        issues=[],
        recommendations=[],
    )

    saved_data = {}

    monkeypatch.setattr(
        service,
        "load_tasks",
        lambda: [task],
    )

    monkeypatch.setattr(
        service,
        "load_availability",
        lambda: availability,
    )

    monkeypatch.setattr(
        service,
        "run_planner",
        lambda tasks, availability: {
            "tasks": tasks,
            "schedule": schedule,
            "review": review,
        },
    )

    monkeypatch.setattr(
        service,
        "save_tasks",
        lambda tasks: saved_data.update({"tasks": tasks}),
    )

    monkeypatch.setattr(
        service,
        "save_schedule",
        lambda schedule: saved_data.update({"schedule": schedule}),
    )

    result_schedule, result_review = service.generate_plan()

    assert result_schedule == schedule
    assert result_review == review
    assert saved_data["tasks"] == [task]
    assert saved_data["schedule"] == schedule


def test_ask_assistant(monkeypatch):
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

    schedule = Schedule()

    monkeypatch.setattr(
        service,
        "load_tasks",
        lambda: [task],
    )

    monkeypatch.setattr(
        service,
        "load_schedule",
        lambda: schedule,
    )

    monkeypatch.setattr(
        service,
        "answer_question",
        lambda question, tasks, schedule: f"Ответ на: {question}",
    )

    result = service.ask_assistant("Какие задания у меня есть?")

    assert result == "Ответ на: Какие задания у меня есть?"
