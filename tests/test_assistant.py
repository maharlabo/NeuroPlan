import pytest

from backend.agents import assistant
from backend.models import Schedule


def test_empty_question():
    with pytest.raises(ValueError):
        assistant.answer_question(
            question="   ",
            tasks=[],
            schedule=Schedule(),
        )


def test_question_too_long():
    with pytest.raises(ValueError):
        assistant.answer_question(
            question="a" * 2001,
            tasks=[],
            schedule=Schedule(),
        )


def test_answer_question(monkeypatch):
    class FakeResponse:
        content = "Привет! Я помогу тебе с расписанием."

    class FakeLLM:
        def invoke(self, prompt):
            assert "Student tasks:" in prompt
            assert "Student schedule:" in prompt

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

    assert answer == "Привет! Я помогу тебе с расписанием."


def test_empty_model_response(monkeypatch):
    class FakeResponse:
        content = "   "

    class FakeLLM:
        def invoke(self, prompt):
            return FakeResponse()

    monkeypatch.setattr(
        assistant,
        "ChatOllama",
        lambda **kwargs: FakeLLM(),
    )

    with pytest.raises(RuntimeError):
        assistant.answer_question(
            question="Привет",
            tasks=[],
            schedule=Schedule(),
        )
