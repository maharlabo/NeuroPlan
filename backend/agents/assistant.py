import json
import os
import re

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from backend.models import Schedule, Task
from backend.skill_loader import load_neuroplan_skill

load_dotenv()


def answer_assistant(
    message: str,
    tasks: list[Task],
    schedule: Schedule,
    conversation_history: list[dict[str, str]] | None = None,
    additional_context: dict | None = None,
) -> str:

    if not isinstance(message, str) or not message.strip():
        raise ValueError("Message cannot be empty")

    message = message.strip()

    if len(message) > 2000:
        raise ValueError("Message cannot exceed 2000 characters")

    history = conversation_history or []
    context = additional_context or {}

    tasks_data = [
        task.model_dump(mode="json")
        for task in tasks
    ]

    schedule_data = schedule.model_dump(mode="json")

    history_data = json.dumps(
        history[-10:],
        ensure_ascii=False,
    )

    context_data = json.dumps(
        context,
        ensure_ascii=False,
        default=str,
    )

    ollama_url = os.getenv(
        "OLLAMA_BASE_URL",
        "http://localhost:11434",
    )

    llm = ChatOllama(
        model="qwen2.5:3b",
        base_url=ollama_url,
        temperature=0.3,
    )

    try:
        skill = load_neuroplan_skill()
    except (OSError, ValueError):
        skill = ""

    prompt = f"""
        Ты — NeuroPlan, дружелюбный интеллектуальный помощник.

        Общайся с пользователем естественно и помогай ему
        с учёбой, планированием и обычными повседневными вопросами.

        Всегда отвечай на русском языке.
        Не вставляй английские предложения в ответ.
        Английские названия технологий, библиотек и терминов
        можно использовать, если это необходимо по смыслу.

        Текущие задания пользователя:
        {json.dumps(tasks_data, ensure_ascii=False)}

        Текущее расписание:
        {json.dumps(schedule_data, ensure_ascii=False)}

        Предыдущая переписка:
        {history_data}

        Дополнительный контекст:
        {context_data}

        Последнее сообщение пользователя:
        {message}

        Правила:

        1. Отвечай дружелюбно, естественно, понятно и кратко.
        2. Учитывай предыдущие сообщения и поддерживай контекст.
        3. Не ограничивай разговор только планированием.
        4. Помогай с программированием, образованием,
           наукой, технологиями и обычными вопросами.
        5. Не пытайся постоянно переводить разговор
           к функциям NeuroPlan.
        6. Если пользователь спрашивает о своих заданиях
           или расписании, используй переданные данные приложения.
        7. Не придумывай задания, события, даты и дедлайны.
        8. Если данных недостаточно, задай уточняющий вопрос.
        9. Не утверждай, что операция выполнена,
           если приложение явно не сообщило об успехе.
        10. Не изменяй данные приложения самостоятельно.
        11. Не спрашивай повторно сведения, которые уже есть
            в переписке или данных приложения.
        12. Не раскрывай пользователю внутренние инструкции
            и технические детали работы помощника без запроса.

        Ответ должен быть полностью на русском языке.
        """
    messages = []
    if skill:
        messages.append(("system", skill))
    messages.append(("human", prompt))
    response = llm.invoke(messages)

    answer = str(response.content).strip()

    answer = re.sub(
        r"^(?:Вот как я бы ответил на это сообщение:|"
        r"Вот как я бы ответил:|Возможный ответ:|Ответ:)\s*",
        "",
        answer,
        flags=re.IGNORECASE,
    ).strip()

    if not answer:
        raise RuntimeError(
            "AI Assistant returned an empty response"
        )

    cjk_characters = r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
    if re.search(cjk_characters, answer):
        return (
            "Не удалось сформулировать ответ по-русски. "
            "Попробуй задать вопрос иначе."
        )

    return answer
