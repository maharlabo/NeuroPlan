import re
from datetime import datetime
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from backend.agents.analyzer import analyze_task
from backend.agents.assistant import answer_assistant
from backend.agents.extractor import extract_details
from backend.agents.intent import IntentType, detect_intent
from backend.agents.reviewer import review_schedule
from backend.agents.scheduler import generate_schedule
from backend.models import (
    CalendarEvent,
    RecurringClass,
    Schedule,
    Task,
    UserSettings,
)
from backend.time_parser import (
    extract_task_daily_minutes_from_answer,
)


class AssistantState(TypedDict, total=False):
    message: str
    tasks: list[Task]
    settings: UserSettings | None
    recurring_classes: list[RecurringClass]
    schedule: Schedule
    now: datetime
    conversation_history: list[dict[str, str]]

    mode: str

    pending_operation: dict | None
    draft_intent: dict | None

    intent: str
    extracted_data: dict
    proposed_operation: dict | None
    review_result: dict | None

    response: str
    confirmed_operation: dict | None
    cancelled: bool


def _to_local_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.replace(tzinfo=None)

    return value


def _parse_datetime(value) -> datetime:
    if isinstance(value, datetime):
        return value

    return datetime.fromisoformat(value)


def _is_cancel_message(message: str) -> bool:
    return bool(
        re.search(
            r"\b(?:отмени|отменить|отмена|стоп|забудь)\b"
            r"|не\s+(?:надо|нужно|добавляй|создавай)",
            message.casefold(),
        )
    )


def _is_resume_message(message: str) -> bool:
    normalized = message.casefold().strip().rstrip(".!?")

    resume_phrases = (
        "продолжим",
        "давай продолжим",
        "продолжи",
        "продолжай",
        "вернемся к операции",
        "вернёмся к операции",
        "вернемся к событию",
        "вернёмся к событию",
        "вернемся к заданию",
        "вернёмся к заданию",
        "вернемся к этому",
        "вернёмся к этому",
        "продолжим добавление",
        "продолжим удаление",
        "продолжим изменение",
        "составь план подготовки",
        "составь план по подготовке",
        "план подготовки",
        "давай составим план подготовки",
        "составь общий план",
    )

    return normalized in resume_phrases


def _looks_like_answer(
    message: str,
    last_assistant_message: str,
) -> bool:
    normalized = message.casefold().strip()

    if not last_assistant_message:
        return False

    if not normalized or len(normalized) > 200:
        return False

    if "?" in normalized:
        return False

    unrelated_starts = (
        "привет",
        "здравствуй",
        "добрый день",
        "доброе утро",
        "добрый вечер",
        "как дела",
        "что такое",
        "почему",
        "зачем",
        "расскажи",
        "объясни",
        "спасибо",
    )

    if normalized.startswith(unrelated_starts):
        return False

    return True


def _looks_like_datetime_answer(message: str) -> bool:
    normalized = message.casefold().strip()

    if not normalized or "?" in normalized:
        return False

    date_pattern = (
        r"\b(?:"
        r"сегодня|завтра|послезавтра|"
        r"понедельник|вторник|среда|среду|"
        r"четверг|пятница|пятницу|"
        r"суббота|субботу|воскресенье|"
        r"\d{1,2}[./-]\d{1,2}|"
        r"\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|"
        r"июля|августа|сентября|октября|ноября|декабря)"
        r")\b"
    )

    return bool(re.search(date_pattern, normalized))


def _is_exam_task(data: dict) -> bool:
    text = " ".join(
        str(data.get(field) or "")
        for field in (
            "task_title",
            "task_subject",
            "task_description",
        )
    ).casefold()

    exam_words = (
        "контрольн",
        "экзамен",
        "зачёт",
        "зачет",
    )

    return any(word in text for word in exam_words)


def _is_unknown_topics_answer(message: str) -> bool:
    normalized = message.casefold().strip().rstrip(".!?")

    unknown_answers = {
        "не знаю",
        "пока не знаю",
        "не знаю темы",
        "темы пока неизвестны",
        "темы неизвестны",
        "составь план подготовки",
        "составь план по подготовке",
        "план подготовки",
        "составь общий план",
        "давай общий план",
    }

    return normalized in unknown_answers


def _merge_extracted_data(
    previous_data: dict,
    new_data: dict,
) -> dict:
    merged = dict(previous_data)

    for key, value in new_data.items():
        if key in {
            "clarification_question",
            "missing_info",
        }:
            continue

        if value is None or value == "" or value == []:
            continue

        merged[key] = value

    merged["clarification_question"] = (
        new_data.get("clarification_question")
    )

    merged["missing_info"] = (
        new_data.get("missing_info") or []
    )

    return merged


def _make_draft(
    intent: IntentType,
    data: dict,
    awaiting_field: str | None = None,
) -> dict:
    saved_data = {
        key: value
        for key, value in data.items()
        if key not in {
            "clarification_question",
            "missing_info",
        }
    }

    return {
        "intent": intent.value,
        "data": saved_data,
        "awaiting_field": awaiting_field,
    }


def _collecting_result(
    intent: IntentType,
    data: dict,
    response: str,
    awaiting_field: str | None = None,
) -> dict:
    return {
        "response": response,
        "proposed_operation": None,
        "confirmed_operation": None,
        "draft_intent": _make_draft(
            intent,
            data,
            awaiting_field=awaiting_field,
        ),
        "mode": "work",
    }


def _format_duration(minutes: int) -> str:
    hours, remaining_minutes = divmod(minutes, 60)

    if hours and remaining_minutes:
        return f"{hours} ч. {remaining_minutes} мин."

    if hours:
        return f"{hours} ч."

    return f"{remaining_minutes} мин."


def _format_schedule_warnings(schedule: Schedule) -> str:
    parts = []

    if schedule.is_feasible:
        parts.append(
            "Всю необходимую учебную нагрузку удалось распределить."
        )
    else:
        parts.append(
            "Внимание: не удалось полностью распределить "
            "учебную нагрузку."
        )

    if schedule.unallocated_minutes:
        parts.append(
            "Нераспределённое время: "
            f"{_format_duration(schedule.unallocated_minutes)}."
        )

    if schedule.warnings:
        parts.append("\nЗамечания и предупреждения:")
        parts.extend(
            f"• {warning}"
            for warning in schedule.warnings
        )

    return "\n".join(parts)


def _find_target_events(
    data: dict,
    schedule: Schedule,
) -> list[CalendarEvent]:
    title = data.get("target_title")
    target_date = data.get("target_date")

    events = schedule.events

    if title:
        normalized_title = title.strip().casefold()

        events = [
            event
            for event in events
            if normalized_title in event.title.casefold()
        ]

    if target_date:
        if isinstance(target_date, str):
            target_date = datetime.fromisoformat(target_date)

        target_day = _to_local_naive(target_date).date()

        events = [
            event
            for event in events
            if _to_local_naive(event.start).date() == target_day
        ]

    return events


def _event_clarification_question(data: dict) -> str | None:
    if not data.get("event_title"):
        return "Как назовём событие?"

    if not data.get("event_start") or not data.get("event_end"):
        return (
            f"На какой день и время запланировать событие "
            f"«{data['event_title']}»? Укажи время начала и окончания."
        )

    if not data.get("event_type"):
        return (
            "К какому типу отнести это событие: "
            "университетское, учебное, личное или другое?"
        )

    return None


def _settings_question(data: dict) -> str | None:
    start_time = data.get("daily_start_time")
    end_time = data.get("daily_end_time")

    if (
        start_time is not None
        and end_time is not None
        and end_time <= start_time
    ):
        return (
            "Время окончания должно быть позже времени начала. "
            "До какого времени ты готов заниматься?"
        )

    questions = []

    if start_time is None:
        questions.append(
            "С какого часа дня ты готов начинать заниматься?"
        )

    if end_time is None:
        questions.append(
            "До какого времени ты готов заниматься? "
            "Например, до 22:00."
        )

    if not questions:
        return None

    if len(questions) == 1:
        return questions[0]

    numbered_questions = "\n".join(
        f"{index}. {question}"
        for index, question in enumerate(questions, start=1)
    )

    return (
        "Перед составлением расписания нужно уточнить "
        "временные границы учебного дня.\n\n"
        f"{numbered_questions}"
    )


# Определение режима и намерения


def detect_intent_node(state: AssistantState) -> dict:
    message = state["message"].strip()
    draft = state.get("draft_intent")
    pending_operation = state.get("pending_operation")

    history = state.get("conversation_history", [])

    last_assistant_message = ""

    for item in reversed(history):
        if item.get("role") == "assistant":
            last_assistant_message = item.get("content", "")
            break

    if (draft or pending_operation) and _is_cancel_message(message):
        return {
            "intent": IntentType.CANCEL_OPERATION.value,
            "mode": "work",
        }

    if draft and _is_resume_message(message):
        return {
            "intent": draft["intent"],
            "mode": "work",
        }

    if draft and draft.get("awaiting_field"):
        return {
            "intent": draft["intent"],
            "mode": "work",
        }

    if pending_operation:
        result = detect_intent(
            message=message,
            has_pending_operation=True,
            draft_intent=None,
            conversation_history=history,
        )

        return {
            "intent": result.intent.value,
            "mode": (
                "work"
                if result.intent in {
                    IntentType.CONFIRM_OPERATION,
                    IntentType.CANCEL_OPERATION,
                }
                else "conversation"
            ),
        }

    if draft:
        draft_intent = draft.get("intent")
        draft_data = draft.get("data", {})

        is_waiting_for_task_title = (
            draft_intent == IntentType.ADD_TASK.value
            and not draft_data.get("task_title")
            and "как называется задание"
            in last_assistant_message.casefold()
        )

        is_waiting_for_task_deadline = (
            draft_intent == IntentType.ADD_TASK.value
            and not draft_data.get("task_deadline")
            and "когда нужно сдать задание"
            in last_assistant_message.casefold()
        )

        is_waiting_for_event_title = (
            draft_intent == IntentType.ADD_EVENT.value
            and not draft_data.get("event_title")
            and "как назовём событие"
            in last_assistant_message.casefold()
        )

        is_waiting_for_event_datetime = (
            draft_intent == IntentType.ADD_EVENT.value
            and draft_data.get("event_title")
            and (
                not draft_data.get("event_start")
                or not draft_data.get("event_end")
            )
            and "на какой день и время"
            in last_assistant_message.casefold()
        )

        is_waiting_for_target_title = (
            draft_intent in {
                IntentType.DELETE_EVENT.value,
                IntentType.UPDATE_EVENT.value,
            }
            and not draft_data.get("target_title")
            and "какое событие нужно найти"
            in last_assistant_message.casefold()
        )

        is_waiting_for_task_topics = (
            draft_intent == IntentType.ADD_TASK.value
            and draft_data.get("task_topics_asked", False)
            and "какие темы входят в контрольную"
            in last_assistant_message.casefold()
        )

        is_waiting_for_task_settings = (
            draft_intent == IntentType.ADD_TASK.value
            and draft_data.get("task_settings_asked", False)
            and (
                "начинать заниматься" in last_assistant_message.casefold()
                or "готов заниматься" in last_assistant_message.casefold()
                or "до какого времени" in last_assistant_message.casefold()
            )
        )

        is_waiting_for_task_difficulty = (
            draft_intent == IntentType.ADD_TASK.value
            and draft_data.get("task_difficulty_asked", False)
            and "сложность" in last_assistant_message.casefold()
        )

        is_waiting_for_settings_update = (
            draft_intent == IntentType.UPDATE_SETTINGS.value
        )

        if (
            is_waiting_for_task_title
            or is_waiting_for_task_deadline
            or is_waiting_for_task_topics
            or is_waiting_for_task_settings
            or is_waiting_for_task_difficulty
            or is_waiting_for_settings_update
        ):
            return {
                "intent": draft_intent,
                "mode": "work",
            }

        if is_waiting_for_event_title or is_waiting_for_target_title:
            if _looks_like_answer(message, last_assistant_message):
                return {
                    "intent": draft_intent,
                    "mode": "work",
                }

        if (
            is_waiting_for_event_datetime
            and _looks_like_datetime_answer(message)
        ):
            return {
                "intent": draft_intent,
                "mode": "work",
            }

    result = detect_intent(
        message=message,
        has_pending_operation=False,
        draft_intent=draft.get("intent") if draft else None,
        conversation_history=history,
    )

    operation_intents = {
        IntentType.ADD_EVENT,
        IntentType.ADD_TASK,
        IntentType.UPDATE_SETTINGS,
        IntentType.UPDATE_EVENT,
        IntentType.DELETE_EVENT,
    }

    if result.intent in operation_intents:
        return {
            "intent": result.intent.value,
            "mode": "work",
        }

    if (
        draft
        and result.intent == IntentType.GENERAL_CHAT
        and _looks_like_answer(message, last_assistant_message)
    ):
        return {
            "intent": draft["intent"],
            "mode": "work",
        }

    return {
        "intent": result.intent.value,
        "mode": "conversation",
    }


def route_intent(state: AssistantState) -> str:
    intent = state["intent"]

    if intent == IntentType.CONFIRM_OPERATION.value:
        return "confirm"

    if intent == IntentType.CANCEL_OPERATION.value:
        return "cancel"

    if intent in {
        IntentType.ADD_EVENT.value,
        IntentType.ADD_TASK.value,
        IntentType.UPDATE_SETTINGS.value,
        IntentType.UPDATE_EVENT.value,
        IntentType.DELETE_EVENT.value,
    }:
        return "extract"

    return "conversation"


# Обычный ответ помощника


def conversation_node(state: AssistantState) -> dict:
    response = answer_assistant(
        message=state["message"],
        tasks=state.get("tasks", []),
        schedule=state.get("schedule", Schedule()),
        conversation_history=state.get(
            "conversation_history",
            [],
        ),
        additional_context={
            "intent": state.get("intent"),
        },
    )

    return {
        "response": response,
        "confirmed_operation": None,
        "cancelled": False,
        "draft_intent": state.get("draft_intent"),
        "pending_operation": state.get("pending_operation"),
        "mode": "conversation",
    }


# Извлечение данных


def extract_node(state: AssistantState) -> dict:
    intent = IntentType(state["intent"])

    draft = state.get("draft_intent") or {}

    if draft.get("intent") == intent.value:
        previous_data = draft.get("data", {})
    else:
        previous_data = {}

    history = state.get("conversation_history", [])

    last_assistant_message = ""

    for item in reversed(history):
        if item.get("role") == "assistant":
            last_assistant_message = item.get("content", "")
            break

    result = extract_details(
        message=state["message"],
        intent=intent,
        current_datetime=state.get("now", datetime.now()),
        conversation_history=history,
    )

    new_data = result.model_dump(mode="json")

    message = state["message"].strip()
    last_assistant_lower = last_assistant_message.casefold()

    # При добавлении задания проверяем настройки отдельно.
    # Это важно, если настройки уже существуют, но заполнены не полностью.
    if intent == IntentType.ADD_TASK:
        settings = state.get("settings")

        settings_are_incomplete = (
            settings is None
            or settings.daily_start_time is None
            or settings.daily_end_time is None
        )

        waiting_for_settings = previous_data.get(
            "task_settings_asked",
            False,
        )

        if settings_are_incomplete or waiting_for_settings:
            settings_result = extract_details(
                message=message,
                intent=IntentType.UPDATE_SETTINGS,
                current_datetime=state.get("now", datetime.now()),
                conversation_history=None,
            )

            settings_data = settings_result.model_dump(mode="json")

            new_data["daily_study_minutes"] = (
                settings_data.get("daily_study_minutes")
            )

            new_data["daily_start_time"] = (
                settings_data.get("daily_start_time")
            )

            new_data["daily_end_time"] = (
                settings_data.get("daily_end_time")
            )

    # При изменении настроек анализируем только новое сообщение.
    if intent == IntentType.UPDATE_SETTINGS:
        settings_result = extract_details(
            message=message,
            intent=IntentType.UPDATE_SETTINGS,
            current_datetime=state.get("now", datetime.now()),
            conversation_history=None,
        )

        new_data["daily_study_minutes"] = (
            settings_result.daily_study_minutes
        )

        new_data["daily_start_time"] = (
            settings_result.daily_start_time
        )

        new_data["daily_end_time"] = (
            settings_result.daily_end_time
        )

    if (
        intent == IntentType.ADD_TASK
        and not previous_data.get("task_title")
        and (
            draft.get("awaiting_field") == "task_title"
            or "как называется задание" in last_assistant_lower
        )
    ):
        # A direct answer to this explicit question is the task title.
        title_answer = message.strip().strip("«»\"' ")
        if title_answer.casefold() not in {
            "не знаю", "пока не знаю", "не важно",
        }:
            new_data["task_title"] = title_answer

    if (
        intent == IntentType.ADD_TASK
        and draft.get("awaiting_field") == "task_daily_study_minutes"
    ):
        daily_minutes = extract_task_daily_minutes_from_answer(message)
        if daily_minutes is not None:
            new_data["task_daily_study_minutes"] = daily_minutes
            new_data["task_daily_study_time_unknown"] = False
        elif message.casefold().strip().rstrip(".!?") in {
            "не знаю", "затрудняюсь", "не могу оценить",
        }:
            new_data["task_daily_study_time_unknown"] = True

    if (
        intent == IntentType.ADD_EVENT
        and not previous_data.get("event_title")
        and "как назовём событие" in last_assistant_lower
    ):
        new_data["event_title"] = message

    if (
        intent in {
            IntentType.DELETE_EVENT,
            IntentType.UPDATE_EVENT,
        }
        and not previous_data.get("target_title")
        and "какое событие нужно найти" in last_assistant_lower
    ):
        new_data["target_title"] = message

    if (
        intent == IntentType.ADD_EVENT
        and previous_data.get("event_title")
        and "как назовём событие" not in last_assistant_lower
    ):
        new_data["event_title"] = None

    merged_data = _merge_extracted_data(
        previous_data,
        new_data,
    )

    if intent == IntentType.ADD_TASK:
        merged_data["task_topics_asked"] = previous_data.get(
            "task_topics_asked",
            False,
        )

        if (
            merged_data["task_topics_asked"]
            and _is_unknown_topics_answer(message)
            and "какие темы входят в контрольную"
            in last_assistant_lower
        ):
            merged_data["task_description"] = (
                "Темы не уточнены. "
                "Необходимо составить общий план подготовки."
            )

        merged_data["task_settings_asked"] = previous_data.get(
            "task_settings_asked",
            False,
        )

        merged_data["task_difficulty_asked"] = previous_data.get(
            "task_difficulty_asked",
            False,
        )

        merged_data["task_difficulty_unknown"] = previous_data.get(
            "task_difficulty_unknown",
            False,
        )

        merged_data["task_daily_study_time_unknown"] = previous_data.get(
            "task_daily_study_time_unknown",
            False,
        )

        waiting_for_difficulty = (
            merged_data["task_difficulty_asked"]
            and "сложность" in last_assistant_lower
        )

        if waiting_for_difficulty:
            merged_data["task_difficulty_unknown"] = bool(
                new_data.get("task_difficulty_unknown", False)
            )

        if draft.get("awaiting_field") == "task_daily_study_minutes":
            merged_data["task_daily_study_time_unknown"] = bool(
                new_data.get("task_daily_study_time_unknown", False)
            )

    return {
        "extracted_data": merged_data,
        "mode": "work",
    }


# Подготовка операций


def prepare_operation_node(state: AssistantState) -> dict:
    intent = IntentType(state["intent"])
    data = state["extracted_data"]

    tasks = state.get("tasks", [])
    settings = state.get("settings")
    recurring_classes = state.get("recurring_classes", [])
    existing_schedule = state.get("schedule", Schedule())

    now = state.get("now", datetime.now())

    # Добавление события

    if intent == IntentType.ADD_EVENT:
        question = _event_clarification_question(data)

        if question:
            return _collecting_result(intent, data, question)

        event = CalendarEvent(
            id=str(uuid4()),
            title=data["event_title"],
            description=data.get("event_description"),
            start=data["event_start"],
            end=data["event_end"],
            type=data["event_type"],
        )

        conflicts = []

        for existing_event in existing_schedule.events:
            first_start = _to_local_naive(event.start)
            first_end = _to_local_naive(event.end)
            second_start = _to_local_naive(existing_event.start)
            second_end = _to_local_naive(existing_event.end)

            if first_start < second_end and second_start < first_end:
                conflicts.append(existing_event.title)

        if conflicts:
            return _collecting_result(
                intent,
                data,
                (
                    "В это время уже есть событие: "
                    + ", ".join(conflicts)
                    + ". Предложи другое время."
                ),
            )

        operation = {
            "type": "add_event",
            "event": event.model_dump(mode="json"),
        }

        return {
            "proposed_operation": operation,
            "draft_intent": None,
            "review_result": None,
            "response": (
                f"Правильно понял: добавить событие "
                f"«{event.title}» "
                f"{event.start.strftime('%d.%m.%Y в %H:%M')} "
                f"— {event.end.strftime('%H:%M')}?"
            ),
            "confirmed_operation": None,
            "mode": "work",
        }

    # Добавление задания

    if intent == IntentType.ADD_TASK:
        if not data.get("task_title"):
            return _collecting_result(
                intent,
                data,
                "Как называется задание?",
                awaiting_field="task_title",
            )

        if not data.get("task_subject"):
            return _collecting_result(
                intent,
                data,
                "По какому предмету это задание?",
                awaiting_field="task_subject",
            )

        if not data.get("task_deadline"):
            return _collecting_result(
                intent,
                data,
                "Когда нужно сдать задание? Укажи дату дедлайна.",
                awaiting_field="task_deadline",
            )

        if (
            _is_exam_task(data)
            and not data.get("task_topics_asked", False)
        ):
            data["task_topics_asked"] = True

            return _collecting_result(
                intent,
                data,
                (
                    "Какие темы входят в контрольную? "
                    "Если пока не знаешь, напиши «не знаю» — "
                    "я составлю общий план подготовки."
                ),
            )

        # Получаем сохранённые настройки и дополняем их новыми значениями.
        settings_data = {
            "daily_study_minutes": (
                data.get("daily_study_minutes")
                if data.get("daily_study_minutes") is not None
                else (
                    settings.daily_study_minutes
                    if settings is not None
                    else 360
                )
            ),
            "daily_start_time": (
                data.get("daily_start_time")
                if data.get("daily_start_time") is not None
                else (
                    settings.daily_start_time
                    if settings is not None
                    else None
                )
            ),
            "daily_end_time": (
                data.get("daily_end_time")
                if data.get("daily_end_time") is not None
                else (
                    settings.daily_end_time
                    if settings is not None
                    else None
                )
            ),
        }

        question = _settings_question(settings_data)

        if question:
            data["task_settings_asked"] = True

            return _collecting_result(
                intent,
                data,
                question,
            )

        settings = UserSettings(**settings_data)

        # Сложность можно сообщить самостоятельно.
        # Если она неизвестна, analyzer оценит её.
        if not data.get("task_difficulty_asked", False):
            data["task_difficulty_asked"] = True

            return _collecting_result(
                intent,
                data,
                (
                    "Какую сложность ты бы поставил заданию "
                    "по шкале от 1 до 5?\n\n"
                    "1 — очень простое, 5 — очень сложное. "
                    "Если затрудняешься, напиши «не знаю» — "
                    "я оценю сложность самостоятельно."
                ),
            )

        if (
            data.get("task_difficulty") is None
            and not data.get("task_difficulty_unknown", False)
        ):
            return _collecting_result(
                intent,
                data,
                (
                    "Укажи сложность задания от 1 до 5 "
                    "или напиши «не знаю»."
                ),
            )

        if (
            data.get("task_daily_study_minutes") is None
            and data.get("task_daily_study_time_unknown", False)
        ):
            return _collecting_result(
                intent,
                data,
                (
                    "Тогда выбери подходящую интенсивность подготовки:\n\n"
                    "• 2 часа в день — умеренная нагрузка;\n"
                    "• 4 часа в день — высокая нагрузка;\n"
                    "• 6 часов и более — интенсивная нагрузка.\n\n"
                    "Если выбираешь нагрузку больше 6 часов, укажи "
                    "точное значение. Можешь также выбрать своё "
                    "значение, например 3 часа в день."
                ),
                awaiting_field="task_daily_study_minutes",
            )

        if data.get("task_daily_study_minutes") is None:
            return _collecting_result(
                intent,
                data,
                (
                    "Сколько времени в день готов уделять "
                    "именно этой задаче? Например: 4 часа или 90 минут. "
                    "Если затрудняешься, напиши «не знаю»."
                ),
                awaiting_field="task_daily_study_minutes",
            )

        deadline_has_time = data.get(
            "task_deadline_has_time",
            False,
        )

        deadline = _parse_datetime(data["task_deadline"])

        if not deadline_has_time:
            deadline = deadline.replace(
                hour=23,
                minute=59,
                second=0,
                microsecond=0,
            )

        task = Task(
            id=str(uuid4()),
            title=data["task_title"],
            subject=data["task_subject"],
            description=data.get("task_description"),
            deadline=deadline,
            difficulty=data.get("task_difficulty"),
            daily_study_target_minutes=data.get("task_daily_study_minutes"),
        )

        task = analyze_task(task)

        proposed_schedule = generate_schedule(
            tasks=tasks + [task],
            recurring_classes=recurring_classes,
            settings=settings,
            existing_schedule=existing_schedule,
            now=now,
        )

        schedule_status = _format_schedule_warnings(
            proposed_schedule
        )

        review = review_schedule(
            tasks=tasks + [task],
            proposed_schedule=proposed_schedule,
            existing_schedule=existing_schedule,
        )

        if not review.is_valid:
            response_parts = [
                "Не удалось подготовить подходящий план.",
                schedule_status,
            ]

            if review.issues:
                response_parts.append(
                    "\nПроблемы при проверке расписания:\n"
                    + "\n".join(
                        f"• {issue}"
                        for issue in review.issues
                    )
                )

            if review.recommendations:
                response_parts.append(
                    "\nРекомендации:\n"
                    + "\n".join(
                        f"• {item}"
                        for item in review.recommendations
                    )
                )

            return _collecting_result(
                intent,
                data,
                "\n\n".join(response_parts),
            )

        # Планировщик распределяет всю незавершённую нагрузку.
        # Сохраняем все новые блоки, а не только блоки добавляемой
        # задачи: иначе старые задачи занимали бы время при расчёте,
        # но их блоки не появлялись бы в календаре.
        proposed_events = proposed_schedule.events

        operation = {
            "type": "add_task",
            "task": task.model_dump(mode="json"),
            "events": [
                event.model_dump(mode="json")
                for event in proposed_events
            ],
        }

        # Сохраняем настройки, если они отсутствовали
        # или были заполнены не полностью.
        settings_were_incomplete = (
            state.get("settings") is None
            or state["settings"].daily_start_time is None
            or state["settings"].daily_end_time is None
        )

        if settings_were_incomplete:
            operation["settings"] = settings.model_dump(mode="json")

        event_descriptions = []
        tasks_by_id = {item.id: item for item in tasks + [task]}

        for event in proposed_events:
            related_task = tasks_by_id.get(event.task_id)
            task_label = (
                related_task.title
                if related_task is not None
                else event.title
            )
            event_descriptions.append(
                f"• {event.start.strftime('%d.%m, %H:%M')} — "
                f"{event.end.strftime('%H:%M')} — {task_label}"
            )

        plan_text = (
            "\n".join(event_descriptions)
            if event_descriptions
            else "Учебные блоки пока не распределены."
        )

        recommendations_text = ""

        if review.recommendations:
            recommendations_text = (
                "\n\n**Рекомендации:**\n"
                + "\n".join(
                    f"• {item}"
                    for item in review.recommendations
                )
            )

        deadline_text = (
            task.deadline.strftime("%d.%m.%Y %H:%M")
            if deadline_has_time
            else task.deadline.strftime("%d.%m.%Y")
        )

        response = (
            f"Я подготовил задание:\n\n"
            f"**{task.title}**\n"
            f"Предмет: {task.subject}\n"
            f"Дедлайн: {deadline_text}\n"
            f"Предварительная оценка сложности: "
            f"{task.difficulty}/5\n"
            f"Желаемое время на эту задачу в день: "
            f"{_format_duration(task.daily_study_target_minutes)}\n"
            f"Общий дневной лимит учёбы для всех задач: "
            f"{_format_duration(settings.daily_study_minutes)}\n"
            f"Ежедневное окно занятий: "
            f"с {settings.daily_start_time} до {settings.daily_end_time}\n"
            f"Предварительный приоритет: {task.priority.value}\n\n"
            f"**Предложенные учебные блоки по всем незавершённым заданиям:**\n"
            f"{plan_text}\n\n"
            f"**Результат планирования:**\n"
            f"{schedule_status}\n\n"
            f"{review.summary}"
            f"{recommendations_text}\n\n"
            f"Добавить задание и сохранить предложенные "
            f"учебные блоки?"
        )

        return {
            "proposed_operation": operation,
            "draft_intent": None,
            "review_result": review.model_dump(mode="json"),
            "response": response,
            "confirmed_operation": None,
            "mode": "work",
        }

    # Изменение общих настроек

    if intent == IntentType.UPDATE_SETTINGS:
        current_study_time = (
            settings.daily_study_minutes
            if settings is not None
            else 360
        )

        current_start_time = (
            settings.daily_start_time
            if settings is not None
            else None
        )

        current_end_time = (
            settings.daily_end_time
            if settings is not None
            else None
        )

        new_study_time = data.get("daily_study_minutes")

        if new_study_time is None:
            new_study_time = current_study_time

        new_start_time = data.get("daily_start_time")

        if new_start_time is None:
            new_start_time = current_start_time

        new_end_time = data.get("daily_end_time")

        if new_end_time is None:
            new_end_time = current_end_time

        settings_data = {
            "daily_study_minutes": new_study_time,
            "daily_start_time": new_start_time,
            "daily_end_time": new_end_time,
        }

        question = _settings_question(settings_data)

        if question:
            return _collecting_result(
                intent,
                data,
                question,
            )

        proposed_settings = UserSettings(**settings_data)

        operation = {
            "type": "update_settings",
            "settings": proposed_settings.model_dump(mode="json"),
        }

        response = (
            "Предлагаю сохранить следующие настройки:\n\n"
            f"Общий дневной лимит учёбы: "
            f"{_format_duration(proposed_settings.daily_study_minutes)} "
            f"в день.\n"
            f"Ежедневное окно занятий: "
            f"с {proposed_settings.daily_start_time} "
            f"до {proposed_settings.daily_end_time}.\n\n"
            "Сохранить изменения?"
        )

        return {
            "proposed_operation": operation,
            "draft_intent": None,
            "response": response,
            "confirmed_operation": None,
            "mode": "work",
        }

    # Поиск события для изменения или удаления

    if intent in {
        IntentType.UPDATE_EVENT,
        IntentType.DELETE_EVENT,
    }:
        target_events = _find_target_events(
            data,
            existing_schedule,
        )

        if not data.get("target_title"):
            return _collecting_result(
                intent,
                data,
                (
                    data.get("clarification_question")
                    or "Какое событие нужно найти? Укажи его название."
                ),
            )

        if not target_events:
            return _collecting_result(
                intent,
                data,
                (
                    f"Не нашёл событие «{data['target_title']}». "
                    "Уточни его название или дату."
                ),
            )

        if len(target_events) > 1:
            descriptions = []

            for event in target_events:
                descriptions.append(
                    f"• {event.title} — "
                    f"{event.start.strftime('%d.%m.%Y %H:%M')}"
                )

            if intent == IntentType.DELETE_EVENT:
                question = (
                    f"Нашёл несколько событий «{data['target_title']}». "
                    f"Какое из них удалить?\n\n"
                    + "\n".join(descriptions)
                )
            else:
                question = (
                    f"Нашёл несколько событий «{data['target_title']}». "
                    f"Какое из них изменить?\n\n"
                    + "\n".join(descriptions)
                )

            return _collecting_result(intent, data, question)

        event = target_events[0]

        if intent == IntentType.DELETE_EVENT:
            operation = {
                "type": "delete_event",
                "event_id": event.id,
            }

            return {
                "proposed_operation": operation,
                "draft_intent": None,
                "response": (
                    f"Удалить событие «{event.title}» "
                    f"от {event.start.strftime('%d.%m.%Y в %H:%M')}?"
                ),
                "confirmed_operation": None,
                "mode": "work",
            }

        new_start = data.get("event_start")
        new_end = data.get("event_end")

        old_start = _to_local_naive(event.start)
        old_end = _to_local_naive(event.end)

        if new_start is not None:
            new_start = _to_local_naive(
                datetime.fromisoformat(new_start)
                if isinstance(new_start, str)
                else new_start
            )
        else:
            new_start = old_start

        if new_end is not None:
            new_end = _to_local_naive(
                datetime.fromisoformat(new_end)
                if isinstance(new_end, str)
                else new_end
            )
        elif data.get("event_start") is not None:
            new_end = new_start + (old_end - old_start)
        else:
            new_end = old_end

        if new_end <= new_start:
            return _collecting_result(
                intent,
                data,
                (
                    "Время окончания должно быть позже времени начала. "
                    "Уточни новый интервал."
                ),
            )

        updated_event = event.model_copy(
            update={
                "title": data.get("event_title") or event.title,
                "description": (
                    data["event_description"]
                    if data.get("event_description") is not None
                    else event.description
                ),
                "start": new_start,
                "end": new_end,
                "type": data.get("event_type") or event.type,
            }
        )

        conflicts = []

        for other_event in existing_schedule.events:
            if other_event.id == event.id:
                continue

            other_start = _to_local_naive(other_event.start)
            other_end = _to_local_naive(other_event.end)

            if new_start < other_end and other_start < new_end:
                conflicts.append(other_event.title)

        if conflicts:
            return _collecting_result(
                intent,
                data,
                (
                    "На это время уже запланировано: "
                    + ", ".join(conflicts)
                    + ". Предложи другое время."
                ),
            )

        operation = {
            "type": "update_event",
            "event": updated_event.model_dump(mode="json"),
        }

        return {
            "proposed_operation": operation,
            "draft_intent": None,
            "response": (
                f"Предлагаю изменить событие «{event.title}»:\n\n"
                f"Новое название: {updated_event.title}\n"
                f"Дата: {new_start.strftime('%d.%m.%Y')}\n"
                f"Время: {new_start.strftime('%H:%M')}–"
                f"{new_end.strftime('%H:%M')}\n\n"
                f"Сохранить изменения?"
            ),
            "confirmed_operation": None,
            "mode": "work",
        }

    return {
        "response": "Не удалось подготовить операцию.",
        "proposed_operation": None,
        "draft_intent": None,
        "confirmed_operation": None,
        "mode": "conversation",
    }


# Подтверждение и отмена


def confirm_node(state: AssistantState) -> dict:
    operation = state.get("pending_operation")

    if operation is None:
        return {
            "response": "Сейчас нет операции, ожидающей подтверждения.",
            "confirmed_operation": None,
            "cancelled": False,
            "mode": "conversation",
        }

    return {
        "response": (
            "Подтверждение получено. "
            "Операция готова к сохранению."
        ),
        "confirmed_operation": operation,
        "pending_operation": None,
        "draft_intent": None,
        "cancelled": False,
        "mode": "conversation",
    }


def cancel_node(state: AssistantState) -> dict:
    has_pending = state.get("pending_operation") is not None
    has_draft = state.get("draft_intent") is not None

    if not has_pending and not has_draft:
        return {
            "response": "Сейчас нет операции, которую можно отменить.",
            "confirmed_operation": None,
            "cancelled": False,
            "mode": "conversation",
        }

    return {
        "response": "Хорошо, операцию отменил. Данные не изменены.",
        "pending_operation": None,
        "draft_intent": None,
        "confirmed_operation": None,
        "cancelled": True,
        "mode": "conversation",
    }


# Построение графа


workflow = StateGraph(AssistantState)

workflow.add_node("detect_intent", detect_intent_node)
workflow.add_node("conversation", conversation_node)
workflow.add_node("extract", extract_node)
workflow.add_node("prepare_operation", prepare_operation_node)
workflow.add_node("confirm", confirm_node)
workflow.add_node("cancel", cancel_node)

workflow.add_edge(START, "detect_intent")

workflow.add_conditional_edges(
    "detect_intent",
    route_intent,
    {
        "conversation": "conversation",
        "extract": "extract",
        "confirm": "confirm",
        "cancel": "cancel",
    },
)

workflow.add_edge("conversation", END)
workflow.add_edge("extract", "prepare_operation")
workflow.add_edge("prepare_operation", END)
workflow.add_edge("confirm", END)
workflow.add_edge("cancel", END)

assistant_graph = workflow.compile()


def run_assistant(
    message: str,
    tasks: list[Task] | None = None,
    recurring_classes: list[RecurringClass] | None = None,
    schedule: Schedule | None = None,
    settings: UserSettings | None = None,
    now: datetime | None = None,
    conversation_history: list[dict[str, str]] | None = None,
    pending_operation: dict | None = None,
    draft_intent: dict | None = None,
    mode: str = "conversation",
) -> AssistantState:
    if not isinstance(message, str) or not message.strip():
        raise ValueError("Message cannot be empty")

    if mode not in {"conversation", "work"}:
        mode = "conversation"

    return assistant_graph.invoke({
        "message": message,
        "tasks": tasks or [],
        "settings": settings,
        "recurring_classes": recurring_classes or [],
        "schedule": schedule or Schedule(),
        "now": now or datetime.now(),
        "conversation_history": conversation_history or [],
        "pending_operation": pending_operation,
        "draft_intent": draft_intent,
        "mode": mode,
        "confirmed_operation": None,
        "proposed_operation": None,
        "response": "",
        "cancelled": False,
    })
