from datetime import date, datetime

import pytest

from backend.agents import analyzer, assistant, reviewer, scheduler
from backend.models import (
    CalendarEvent,
    EventType,
    Priority,
    RecurringClass,
    Schedule,
    Task,
    UserSettings,
)


def make_task(**overrides):
    values = {
        "id": "task-1",
        "title": "Лабораторная работа",
        "subject": "Python",
        "deadline": datetime(2026, 12, 5, 18),
        "daily_study_target_minutes": 60,
        "difficulty": 3,
        "priority": Priority.MEDIUM,
    }
    values.update(overrides)
    return Task(**values)


def test_analyzer_uses_structured_mock(monkeypatch):
    class StructuredLLM:
        def invoke(self, prompt):
            assert "Лабораторная работа" in prompt
            return analyzer.AnalysisResult(difficulty=4, priority="high")

    class FakeLLM:
        def with_structured_output(self, model, method):
            assert model is analyzer.AnalysisResult
            assert method == "json_schema"
            return StructuredLLM()

    monkeypatch.setattr(analyzer, "ChatOllama", lambda **_: FakeLLM())
    result = analyzer.analyze_task(make_task(difficulty=None))
    assert result.difficulty == 4
    assert result.priority == Priority.HIGH


def test_scheduler_respects_classes_and_daily_limit():
    settings = UserSettings(
        daily_study_minutes=60,
        daily_start_time="08:00",
        daily_end_time="22:00",
        daily_commute_minutes=0,
        daily_rest_minutes=30,
    )
    recurring = RecurringClass(
        id="class-1", title="Пара", day_of_week=2,
        start_time="09:00", end_time="11:00",
    )
    result = scheduler.generate_schedule(
        [make_task()], [recurring], settings,
        now=datetime(2026, 12, 2, 8),
    )
    assert result.events
    assert result.is_feasible
    minutes_by_day = {}
    for event in result.events:
        minutes_by_day[event.start.date()] = (
            minutes_by_day.get(event.start.date(), 0)
            + int((event.end - event.start).total_seconds() // 60)
        )
    assert minutes_by_day == {
        date(2026, 12, 2): 60,
        date(2026, 12, 3): 60,
        date(2026, 12, 4): 60,
    }
    assert all(
        minutes <= settings.daily_study_minutes
        for minutes in minutes_by_day.values()
    )
    assert all(
        event.end <= datetime(2026, 12, 2, 9)
        or event.start >= datetime(2026, 12, 2, 11, 30)
        for event in result.events
    )


def test_reviewer_reports_overlapping_proposed_events():
    task = make_task()
    events = [
        CalendarEvent(
            id="event-1", task_id=task.id, title="Блок 1",
            start=datetime(2026, 12, 2, 9),
            end=datetime(2026, 12, 2, 10), type=EventType.STUDY,
        ),
        CalendarEvent(
            id="event-2", task_id=task.id, title="Блок 2",
            start=datetime(2026, 12, 2, 9, 30),
            end=datetime(2026, 12, 2, 10, 30), type=EventType.STUDY,
        ),
    ]
    result = reviewer.review_schedule([task], Schedule(events=events))
    assert result.is_valid is False
    assert any("пересекаются" in issue for issue in result.issues)


def test_assistant_uses_current_string_prompt(monkeypatch):
    class FakeResponse:
        content = "Я помогу тебе организовать расписание."

    class FakeLLM:
        def invoke(self, prompt):
            assert prompt[0][0] == "system"
            assert prompt[-1][0] == "human"
            prompt = prompt[-1][1]
            assert "Чем ты можешь помочь?" in prompt
            assert "Всегда отвечай на русском языке" in prompt
            return FakeResponse()

    monkeypatch.setattr(assistant, "ChatOllama", lambda **_: FakeLLM())
    answer = assistant.answer_assistant(
        "Чем ты можешь помочь?", [], Schedule()
    )
    assert answer == "Я помогу тебе организовать расписание."


@pytest.mark.parametrize("message", ["", " " , "a" * 2001])
def test_assistant_rejects_invalid_message(message):
    with pytest.raises(ValueError):
        assistant.answer_assistant(message, [], Schedule())
