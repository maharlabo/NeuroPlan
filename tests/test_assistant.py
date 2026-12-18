import pytest

from backend.agents import assistant
from backend.models import Schedule


def test_empty_message():
    with pytest.raises(ValueError):
        assistant.answer_assistant(
            message="   ",
            tasks=[],
            schedule=Schedule(),
        )


def test_message_too_long():
    with pytest.raises(ValueError):
        assistant.answer_assistant(
            message="a" * 2001,
            tasks=[],
            schedule=Schedule(),
        )


def test_answer_assistant_uses_conversation_rules(monkeypatch):
    class FakeResponse:
        content = "Давай! Как прошёл твой день?"

    class FakeLLM:
        def invoke(self, prompt):
            assert prompt[0][0] == "system"
            assert prompt[-1][0] == "human"
            prompt = prompt[-1][1]
            assert "Всегда отвечай на русском языке" in prompt
            assert "Предыдущая переписка:" in prompt
            assert "Текущие задания пользователя:" in prompt
            return FakeResponse()

    monkeypatch.setattr(
        assistant,
        "ChatOllama",
        lambda **kwargs: FakeLLM(),
    )

    answer = assistant.answer_assistant(
        message="го",
        tasks=[],
        schedule=Schedule(),
        conversation_history=[
            {"role": "assistant", "content": "О чём поговорим?"},
        ],
    )

    assert answer == "Давай! Как прошёл твой день?"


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
        assistant.answer_assistant(
            message="Привет",
            tasks=[],
            schedule=Schedule(),
        )


@pytest.mark.parametrize(
    "prefix",
    [
        "Вот как я бы ответил на это сообщение:",
        "Вот как я бы ответил:",
        "Возможный ответ:",
        "Ответ:",
    ],
)
def test_meta_prefix_is_removed(monkeypatch, prefix):
    class FakeResponse:
        content = f"{prefix} Всё готово!"

    class FakeLLM:
        def invoke(self, prompt):
            assert prompt[-1][0] == "human"
            return FakeResponse()

    monkeypatch.setattr(assistant, "ChatOllama", lambda **_: FakeLLM())

    answer = assistant.answer_assistant("Привет", [], Schedule())
    assert answer == "Всё готово!"


def test_regular_response_keeps_embedded_prefix(monkeypatch):
    class FakeResponse:
        content = "Укажи ответ: это часть обычной фразы."

    class FakeLLM:
        def invoke(self, prompt):
            return FakeResponse()

    monkeypatch.setattr(assistant, "ChatOllama", lambda **_: FakeLLM())

    assert assistant.answer_assistant("Привет", [], Schedule()) == (
        "Укажи ответ: это часть обычной фразы."
    )


def test_cjk_response_is_replaced_with_russian_fallback(monkeypatch):
    class FakeResponse:
        content = "Хорошо，謝謝！(中文说明)"

    class FakeLLM:
        def invoke(self, prompt):
            return FakeResponse()

    monkeypatch.setattr(
        assistant,
        "ChatOllama",
        lambda **kwargs: FakeLLM(),
    )

    answer = assistant.answer_assistant(
        message="как дела?",
        tasks=[],
        schedule=Schedule(),
    )

    assert answer == (
        "Не удалось сформулировать ответ по-русски. "
        "Попробуй задать вопрос иначе."
    )
