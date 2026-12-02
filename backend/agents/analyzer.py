import os

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from backend.models import Priority, Task

load_dotenv()


class AnalysisResult(BaseModel):
    difficulty: int = Field(ge=1, le=5)
    priority: Priority


def analyze_task(task: Task) -> Task:
    ollama_url = os.getenv(
        "OLLAMA_BASE_URL",
        "http://localhost:11434",
    )

    llm = ChatOllama(
        model="qwen2.5:3b",
        base_url=ollama_url,
        temperature=0,
    )

    structured_llm = llm.with_structured_output(
        AnalysisResult,
        method="json_schema",
    )

    if task.difficulty is None:
        difficulty_instruction = (
            "Оцени сложность самостоятельно. "
            "Используй целое число от 1 до 5."
        )
    else:
        difficulty_instruction = (
            f"Пользователь указал сложность {task.difficulty}/5. "
            "Обязательно сохрани это значение."
        )

    result = structured_llm.invoke(
        f"""
        Ты — аналитический компонент NeuroPlan.
        Оцени только сложность и приоритет учебного задания.

        Информация о задании:
        Название: {task.title}
        Предмет: {task.subject}
        Описание: {task.description or "Не указано"}
        Срок сдачи: {task.deadline.isoformat()}

        Сложность:
        Целое число от 1 до 5.
        1 — очень простое задание.
        5 — очень сложное задание.
        {difficulty_instruction}

        Приоритет:
        low — низкий.
        medium — средний.
        high — высокий.
        Учитывай близость срока сдачи и важность задания.

        Не оценивай и не предполагай общую длительность подготовки.
        Не изменяй значения, которые сообщил пользователь.
        Верни только сложность и приоритет.
        """
    )

    if task.difficulty is None:
        task.difficulty = result.difficulty

    task.priority = result.priority

    return task
