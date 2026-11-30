from datetime import datetime

import pytest

from backend.agents import analyzer, assistant, reviewer, scheduler
from backend.models import (
    Availability,
    Priority,
    Schedule,
    ScheduleEvent,
    Task,
)


def create_task(
    task_id="1",
    estimated_duration=60,
    difficulty=3,
    priority=Priority.MEDIUM,
):
    return Task(
        id=task_id,
        title="Лабораторная работа",
        subject="Python",
        description="Реализовать приложение",
        deadline="2026-12-05T18:00:00",
        estimated_duration=estimated_duration,
        difficulty=difficulty,
        priority=priority,
    )


# ANALYZER


def test_analyze_task(monkeypatch):
    class FakeStructuredLLM:
        def invoke(self, prompt):
            assert "Лабораторная работа" in prompt

            return analyzer.AnalysisResult(
                difficulty=4,
                estimated_duration=120,
                priority=Priority.HIGH,
            )

    class FakeLLM:
        def with_structured_output(self, model, method):
            assert model == analyzer.AnalysisResult
            return FakeStructuredLLM()

    monkeypatch.setattr(
        analyzer,
        "ChatOllama",
        lambda **kwargs: FakeLLM(),
    )

    task = Task(
        id="1",
        title="Лабораторная работа",
        subject="Python",
        description="Реализовать приложение",
        deadline="2026-12-05T18:00:00",
    )

    result = analyzer.analyze_task(task)

    assert result.difficulty == 4
    assert result.estimated_duration == 120
    assert result.priority == Priority.HIGH


# SCHEDULER


def test_generate_schedule():
    task = create_task(estimated_duration=120)

    availability = [
        Availability(
            day_of_week=1,
            start_time="09:00",
            end_time="13:00",
        )
    ]

    schedule = scheduler.generate_schedule(
        tasks=[task],
        availability=availability,
        now=datetime(2026, 12, 1, 8, 0),
    )

    assert len(schedule.events) == 2

    assert schedule.events[0].start == datetime(2026, 12, 1, 9, 0)

    assert schedule.events[0].end == datetime(2026, 12, 1, 10, 30)

    assert schedule.events[1].start == datetime(2026, 12, 1, 10, 45)


# REVIEWER


def test_review_schedule(monkeypatch):
    class FakeStructuredLLM:
        def invoke(self, prompt):
            assert "Лабораторная работа" in prompt

            return reviewer.ReviewResult(
                is_valid=True,
                summary="Расписание составлено корректно",
                issues=[],
                recommendations=[],
            )

    class FakeLLM:
        def with_structured_output(self, model, method):
            assert model == reviewer.ReviewResult
            return FakeStructuredLLM()

    monkeypatch.setattr(
        reviewer,
        "ChatOllama",
        lambda **kwargs: FakeLLM(),
    )

    task = create_task(estimated_duration=60)

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="1",
                title="Лабораторная работа",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 10, 0),
            )
        ]
    )

    result = reviewer.review_schedule(
        tasks=[task],
        schedule=schedule,
    )

    assert result.is_valid is True
    assert result.issues == []
    assert isinstance(result.summary, str)


def test_review_schedule_with_issues(monkeypatch):
    class FakeStructuredLLM:
        def invoke(self, prompt):
            return reviewer.ReviewResult(
                is_valid=True,
                summary="Расписание проверено",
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

    task = create_task(estimated_duration=120)

    schedule = Schedule(
        events=[
            ScheduleEvent(
                task_id="1",
                title="Лабораторная работа",
                start=datetime(2026, 12, 1, 9, 0),
                end=datetime(2026, 12, 1, 10, 0),
            )
        ]
    )

    result = reviewer.review_schedule(
        tasks=[task],
        schedule=schedule,
    )

    assert result.is_valid is False
    assert any("60 minutes" in issue for issue in result.issues)


# ASSISTANT


def test_answer_question(monkeypatch):
    class FakeResponse:
        content = "Я помогу тебе организовать расписание."

    class FakeLLM:
        def invoke(self, prompt):
            assert "Чем ты можешь помочь?" in prompt
            return FakeResponse()

    monkeypatch.setattr(
        assistant,
        "ChatOllama",
        lambda **kwargs: FakeLLM(),
    )

    answer = assistant.answer_question(
        question="Чем ты можешь помочь?",
        tasks=[],
        schedule=Schedule(),
    )

    assert answer == "Я помогу тебе организовать расписание."


def test_assistant_empty_question():
    with pytest.raises(ValueError):
        assistant.answer_question(
            question="   ",
            tasks=[],
            schedule=Schedule(),
        )


def test_assistant_question_too_long():
    with pytest.raises(ValueError):
        assistant.answer_question(
            question="a" * 2001,
            tasks=[],
            schedule=Schedule(),
        )
