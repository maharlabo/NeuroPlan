
import os
from enum import Enum

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from pydantic import BaseModel

load_dotenv()


class IntentType(str, Enum):
    ADD_EVENT = "add_event"
    UPDATE_EVENT = "update_event"
    DELETE_EVENT = "delete_event"

    ADD_TASK = "add_task"
    UPDATE_TASK = "update_task"
    DELETE_TASK = "delete_task"

    UPDATE_SETTINGS = "update_settings"

    CONFIRM_OPERATION = "confirm_operation"
    CANCEL_OPERATION = "cancel_operation"

    ASK_QUESTION = "ask_question"
    GENERAL_CHAT = "general_chat"


class IntentResult(BaseModel):
    intent: IntentType
    explanation: str


def detect_intent(
    message: str,
    has_pending_operation: bool = False,
    draft_intent: str | None = None,
    conversation_history: list[dict[str, str]] | None = None,
) -> IntentResult:

    if not isinstance(message, str):
        raise TypeError("Message must be a string")

    message = message.strip()

    if not message:
        return IntentResult(
            intent=IntentType.GENERAL_CHAT,
            explanation="Empty message.",
        )

    if len(message) > 2000:
        return IntentResult(
            intent=IntentType.GENERAL_CHAT,
            explanation="Message is too long.",
        )

    normalized_message = message.casefold().strip()

    if has_pending_operation:
        confirmation_words = {
            "да",
            "давай",
            "подтверждаю",
            "подтверждаю операцию",
            "согласен",
            "согласна",
            "верно",
            "всё верно",
            "все верно",
            "ок",
            "окей",
        }

        cancellation_words = {
            "нет",
            "отмена",
            "отмени",
            "не надо",
            "не нужно",
            "не подтверждаю",
            "отказываюсь",
        }

        if normalized_message in confirmation_words:
            return IntentResult(
                intent=IntentType.CONFIRM_OPERATION,
                explanation="User confirmed the proposed operation.",
            )

        if normalized_message in cancellation_words:
            return IntentResult(
                intent=IntentType.CANCEL_OPERATION,
                explanation="User cancelled the proposed operation.",
            )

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
        IntentResult,
        method="json_schema",
    )

    recent_history = (conversation_history or [])[-8:]

    history_data = [
        {
            "role": item.get("role", ""),
            "content": item.get("content", ""),
        }
        for item in recent_history
    ]

    result = structured_llm.invoke(
        f"""
        Ты — интеллектуальный классификатор намерений для NeuroPlan,
        приложения-планировщика студента.

        Определи намерение пользователя по его сообщению
        и истории диалога.

        ДОСТУПНЫЕ НАМЕРЕНИЯ:

        ADD_EVENT:
        Добавить новое событие в календарь.

        UPDATE_EVENT:
        Изменить существующее событие.

        DELETE_EVENT:
        Удалить существующее событие.

        ADD_TASK:
        Создать учебное задание или организовать подготовку.

        UPDATE_TASK:
        Изменить существующее учебное задание.

        DELETE_TASK:
        Удалить существующее учебное задание.

        UPDATE_SETTINGS:
        Изменить общие настройки планирования:
        - общий дневной лимит учёбы для всех задач;
        - время начала и окончания самостоятельных занятий.

        Примеры UPDATE_SETTINGS:
        «Теперь могу заниматься 6 часов в день».
        «Измени мой дневной лимит учёбы на 5 часов».
        «Хочу начинать заниматься с 10:00».
        «Теперь готов заниматься до 21:00».

        CONFIRM_OPERATION:
        Подтвердить предложенную операцию.

        CANCEL_OPERATION:
        Отменить предложенную операцию.

        ASK_QUESTION:
        Задать вопрос о NeuroPlan, заданиях, расписании
        или возможностях приложения.

        GENERAL_CHAT:
        Приветствия, благодарности, обычный разговор
        и сообщения, не связанные с операциями планировщика.

        ВАЖНЫЕ ПРАВИЛА:

        1. Не классифицируй обычное добавление задания
           как UPDATE_SETTINGS только потому, что в сообщении
           упоминается длительность самого задания.

        2. Если пользователь говорит о времени, которое
           он готов выделять на учёбу каждый день в целом,
           используй UPDATE_SETTINGS.

        3. Если пользователь меняет время начала или окончания
           самостоятельных занятий, используй UPDATE_SETTINGS.

        4. Если пользователь отвечает на уточняющий вопрос
           в рамках незавершённой операции, учитывай историю
           диалога и draft_intent.

        5. Не считай короткий ответ пользователя новой операцией,
           если он продолжает предыдущий диалог.

        История диалога:
        {history_data}

        Предыдущее намерение:
        {draft_intent or "Отсутствует"}

        Последнее сообщение:
        {message}

        Верни одно наиболее подходящее намерение.
        """
    )

    return result