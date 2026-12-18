from datetime import datetime

from backend.agents import analyzer
from backend.models import Task


def test_analyze_task_uses_mocked_structured_output(monkeypatch):
    class FakeStructuredLLM:
        def invoke(self, prompt):
            assert "Лабораторная работа по Python" in prompt
            return analyzer.AnalysisResult(
                difficulty=4,
                priority="high",
            )

    class FakeLLM:
        def with_structured_output(self, model, method):
            assert model is analyzer.AnalysisResult
            assert method == "json_schema"
            return FakeStructuredLLM()

    monkeypatch.setattr(
        analyzer,
        "ChatOllama",
        lambda **_kwargs: FakeLLM(),
    )
    task = Task(
        id="test-1",
        title="Лабораторная работа по Python",
        subject="Программирование",
        description=(
            "Необходимо реализовать несколько классов, "
            "добавить обработку ошибок и написать тесты."
        ),
        deadline=datetime(2026, 12, 3, 18, 0),
    )

    result = analyzer.analyze_task(task)

    assert 1 <= result.difficulty <= 5
    assert result.priority.value == "high"
