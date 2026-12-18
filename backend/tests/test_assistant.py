import pytest

from backend.agents import assistant
from backend.models import Schedule


def test_empty_message():
    with pytest.raises(ValueError):
        assistant.answer_assistant(
            message="   ", tasks=[], schedule=Schedule()
        )


def test_message_too_long():
    with pytest.raises(ValueError):
        assistant.answer_assistant(
            message="a" * 2001, tasks=[], schedule=Schedule()
        )


def test_assistant_uses_separate_system_and_chat_messages(monkeypatch):
    class FakeResponse:
        content = "Классно! Надеюсь, так и будет."

    class FakeLLM:
        def invoke(self, prompt):
            assert prompt[0][0] == "system"
            assert prompt[-1][0] == "human"
            prompt = prompt[-1][1]
            assert "Всегда отвечай на русском языке" in prompt
            assert "написал хорошо, думаю на пять" in prompt
            assert "Классно!" in prompt
            return FakeResponse()

    monkeypatch.setattr(assistant, "ChatOllama", lambda **kwargs: FakeLLM())

    answer = assistant.answer_assistant(
        message="написал хорошо, думаю на пять",
        tasks=[],
        schedule=Schedule(),
        conversation_history=[
            {"role": "user", "content": "была контрольная"},
            {"role": "assistant", "content": "Классно!"},
        ],
    )
    assert answer == "Классно! Надеюсь, так и будет."


def test_strips_meta_prefix(monkeypatch):
    class FakeResponse:
        content = "Вот как я бы ответил на это сообщение:\n\nКлассно!"

    class FakeLLM:
        def invoke(self, messages):
            return FakeResponse()

    monkeypatch.setattr(assistant, "ChatOllama", lambda **kwargs: FakeLLM())
    answer = assistant.answer_assistant(
        message="привет", tasks=[], schedule=Schedule()
    )
    assert answer == "Классно!"


def test_empty_model_response(monkeypatch):
    class FakeResponse:
        content = "   "

    class FakeLLM:
        def invoke(self, messages):
            return FakeResponse()

    monkeypatch.setattr(assistant, "ChatOllama", lambda **kwargs: FakeLLM())
    with pytest.raises(RuntimeError):
        assistant.answer_assistant(
            message="Привет", tasks=[], schedule=Schedule()
        )
