from datetime import datetime

from backend.agents.analyzer import analyze_task
from backend.models import Task


def test_analyze_task():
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

    result = analyze_task(task)

    assert 1 <= result.difficulty <= 5
    assert result.estimated_duration > 0
    assert result.priority is not None

    print("\nРезультат анализа:")
    print("Сложность:", result.difficulty)
    print("Время:", result.estimated_duration, "минут")
    print("Приоритет:", result.priority.value)
