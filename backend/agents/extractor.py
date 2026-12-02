
import json
import os
import re
from datetime import datetime, timedelta

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field, field_validator

from backend.agents.intent import IntentType
from backend.models import EventType

load_dotenv()


class ExtractionResult(BaseModel):
    event_title: str | None = None
    event_description: str | None = None
    event_start: datetime | None = None
    event_end: datetime | None = None
    event_type: EventType | None = None

    task_title: str | None = None
    task_subject: str | None = None
    task_description: str | None = None
    task_deadline: datetime | None = None
    task_deadline_has_time: bool = False
    task_difficulty: int | None = Field(default=None, ge=1, le=5)
    task_daily_study_minutes: int | None = Field(
        default=None,
        gt=0,
        le=1440,
    )
    task_daily_study_time_unknown: bool = False
    task_difficulty_unknown: bool = False

    daily_study_minutes: int | None = Field(
        default=None,
        gt=0,
        le=1440,
    )
    daily_start_time: str | None = None
    daily_end_time: str | None = None

    target_title: str | None = None
    target_date: datetime | None = None

    missing_info: list[str] = Field(default_factory=list)
    clarification_question: str | None = None

    @field_validator(
        "event_start",
        "event_end",
        "task_deadline",
        "target_date",
        mode="before",
    )
    @classmethod
    def validate_datetime_before_parsing(cls, value):
        if value is None:
            return None

        if isinstance(value, str):
            if re.match(r"^0000-", value):
                return None

        return value


def _make_local_naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None

    if value.tzinfo is not None:
        return value.replace(tzinfo=None)

    return value


def _duration_to_minutes(value: str) -> int | None:
    value = value.casefold().strip().replace(",", ".")

    if value == "полчаса":
        return 30

    if value in {"полтора", "полторы"}:
        return 90

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*"
        r"(час(?:а|ов)?|ч|минут(?:а|ы)?|мин)",
        value,
    )

    if not match:
        return None

    amount = float(match.group(1))
    unit = match.group(2)

    if unit.startswith(("час", "ч")):
        minutes = round(amount * 60)
    else:
        minutes = round(amount)

    if 0 < minutes <= 1440:
        return minutes

    return None


def _extract_duration_near_pattern(
    message: str,
    pattern: str,
) -> int | None:
    text = message.casefold().replace(",", ".")

    duration_pattern = (
        r"полчаса|полтора|полторы|"
        r"\d+(?:\.\d+)?\s*"
        r"(?:час(?:а|ов)?|ч\b|минут(?:а|ы)?|мин\b)"
    )

    duration_matches = list(
        re.finditer(duration_pattern, text)
    )

    concept_matches = list(
        re.finditer(pattern, text)
    )

    candidates = []

    for concept in concept_matches:
        for duration in duration_matches:
            if duration.end() <= concept.start():
                distance = concept.start() - duration.end()
            elif concept.end() <= duration.start():
                distance = duration.start() - concept.end()
            else:
                distance = 0

            if distance > 35:
                continue

            between = (
                text[duration.end():concept.start()]
                if duration.end() <= concept.start()
                else text[concept.end():duration.start()]
            )

            if re.search(r"[.!?;]", between):
                continue

            minutes = _duration_to_minutes(duration.group())

            if minutes is not None:
                candidates.append((distance, minutes))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _extract_daily_study_minutes(
    message: str,
) -> int | None:
    patterns = (
        r"уч[её]б\w*",
        r"занимат\w*",
        r"учит\w*",
        r"подготовк\w*",
    )

    for pattern in patterns:
        value = _extract_duration_near_pattern(
            message,
            pattern,
        )

        if value is not None:
            return value

    return None


def _extract_daily_start_time(message: str) -> str | None:
    text = message.casefold().replace(",", ".")

    match = re.search(
        r"\bс\s*(\d{1,2})"
        r"(?::(\d{2}))?"
        r"\s*(утра|утром|дня|днём|днем|вечера|вечером|ночи|"
        r"час(?:а|ов)?)?\b",
        text,
    )

    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    period = match.group(3)

    if hour > 23 or minute > 59:
        return None

    if period in {"утра", "утром"}:
        if hour == 12:
            hour = 0
        elif hour > 12:
            return None

    elif period in {"дня", "днём", "днем", "вечера", "вечером"}:
        if 1 <= hour <= 11:
            hour += 12

    elif period == "ночи":
        if hour == 12:
            hour = 0
        elif hour > 6:
            return None

    return f"{hour:02d}:{minute:02d}"


def _extract_daily_end_time(message: str) -> str | None:
    text = message.casefold().replace(",", ".")

    if re.search(r"\bдо\s+полуноч\w*", text):
        return "23:59"

    match = re.search(
        r"\bдо\s*(\d{1,2})"
        r"(?::(\d{2}))?"
        r"\s*(утра|утром|дня|днём|днем|вечера|вечером|ночи|"
        r"час(?:а|ов)?)?\b",
        text,
    )

    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    period = match.group(3)

    if hour > 23 or minute > 59:
        return None

    if period in {"утра", "утром"}:
        if hour == 12:
            hour = 0
        elif hour > 12:
            return None

    elif period in {"дня", "днём", "днем", "вечера", "вечером"}:
        if 1 <= hour <= 11:
            hour += 12

    elif period == "ночи":
        if hour == 12:
            hour = 0
        elif hour > 6:
            return None

    elif period is None and hour <= 12:
        return None

    return f"{hour:02d}:{minute:02d}"


def _extract_explicit_event_title(message: str) -> str | None:
    patterns = [
        r"(?:называется|под названием)\s*[«\"']?([^,.;!?«»\"']+)",
        r"название(?:\s+события)?\s*[:\-]\s*[«\"']?([^,.;!?«»\"']+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)

        if match:
            title = match.group(1).strip().strip("«»\"' ")

            if title:
                return title

    return None


def _extract_short_event_title(message: str) -> str | None:
    title = message.strip().strip("«»\"' ")

    if not title or len(title) > 50 or re.search(r"\d", title):
        return None

    excluded_phrases = {
        "добавь событие",
        "новое событие",
        "событие",
        "мероприятие",
        "не знаю",
        "не важно",
    }

    if title.casefold() in excluded_phrases:
        return None

    if not re.search(r"[а-яёa-z]", title, re.IGNORECASE):
        return None

    excluded_words = (
        "сегодня", "завтра", "послезавтра",
        "понедельник", "вторник", "среда",
        "четверг", "пятница", "суббота", "воскресенье",
        "утра", "вечера", "часов", "минут",
        "добавь", "создай", "запланируй",
    )

    if any(word in title.casefold() for word in excluded_words):
        return None

    return title


def _validate_event_title(
    result: ExtractionResult,
    message: str,
    conversation_history: list[dict[str, str]] | None,
) -> None:
    explicit_title = _extract_explicit_event_title(message)

    if explicit_title:
        result.event_title = explicit_title
        return

    if not result.event_title:
        return

    title = result.event_title.strip()

    generic_titles = {
        "событие",
        "мероприятие",
        "новое событие",
        "календарное событие",
    }

    if title.casefold() in generic_titles:
        result.event_title = None
        return

    user_messages = [
        item.get("content", "")
        for item in (conversation_history or [])
        if item.get("role") == "user"
    ]

    user_messages.append(message)

    if title.casefold() not in " ".join(user_messages).casefold():
        result.event_title = None


def _extract_weekday_date(
    message: str,
    current_datetime: datetime,
) -> datetime | None:
    weekday_patterns = {
        0: r"понедельник\w*|\bпн\b",
        1: r"вторник\w*|\bвт\b",
        2: r"сред\w*|\bср\b",
        3: r"четверг\w*|\bчт\b",
        4: r"пятниц\w*|\bпт\b",
        5: r"суббот\w*|\bсб\b",
        6: r"воскресень\w*|\bвс\b",
    }

    text = message.casefold()

    if "послезавтра" in text:
        days = 2
    elif "завтра" in text:
        days = 1
    elif "сегодня" in text:
        days = 0
    else:
        days = None

    if days is not None:
        return (
            current_datetime.replace(
                hour=0,
                minute=0,
                second=0,
                microsecond=0,
            )
            + timedelta(days=days)
        )

    for weekday, pattern in weekday_patterns.items():
        if re.search(pattern, text):
            days_ahead = (
                weekday - current_datetime.weekday()
            ) % 7

            if days_ahead == 0 and "следующ" in text:
                days_ahead = 7

            return (
                current_datetime.replace(
                    hour=0,
                    minute=0,
                    second=0,
                    microsecond=0,
                )
                + timedelta(days=days_ahead)
            )

    return None


def _extract_month_date(
    message: str,
    current_datetime: datetime,
) -> datetime | None:
    months = {
        "января": 1,
        "февраля": 2,
        "марта": 3,
        "апреля": 4,
        "мая": 5,
        "июня": 6,
        "июля": 7,
        "августа": 8,
        "сентября": 9,
        "октября": 10,
        "ноября": 11,
        "декабря": 12,
    }

    month_pattern = "|".join(months)

    match = re.search(
        rf"\b(\d{{1,2}})\s+({month_pattern})"
        rf"(?:\s+(\d{{4}}))?\b",
        message.casefold(),
    )

    if not match:
        return None

    day = int(match.group(1))
    month = months[match.group(2)]
    year_text = match.group(3)

    if year_text:
        year = int(year_text)
    else:
        year = current_datetime.year

    try:
        target_date = datetime(year, month, day)
    except ValueError:
        return None

    if not year_text and target_date.date() < current_datetime.date():
        try:
            target_date = target_date.replace(year=year + 1)
        except ValueError:
            return None

    return target_date


def _extract_explicit_time(message: str) -> tuple[int, int] | None:
    patterns = [
        r"\b(?:в|к|до)\s*(\d{1,2}):(\d{2})\b",
        r"\b(?:в|к|до)\s*(\d{1,2})\s*час(?:а|ов)?\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, message.casefold())

        if not match:
            continue

        hour = int(match.group(1))
        minute = int(match.group(2)) if match.lastindex == 2 else 0

        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute

    return None


def _has_explicit_date(message: str) -> bool:
    date_patterns = [
        r"\bсегодня\b",
        r"\bзавтра\b",
        r"\bпослезавтра\b",
        r"\bпонедельник\w*\b",
        r"\bвторник\w*\b",
        r"\bсред\w*\b",
        r"\bчетверг\w*\b",
        r"\bпятниц\w*\b",
        r"\bсуббот\w*\b",
        r"\bвоскресень\w*\b",
        r"\b\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?\b",
        r"\b\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|"
        r"июля|августа|сентября|октября|ноября|декабря)\b",
    ]

    text = message.casefold()

    return any(re.search(pattern, text) for pattern in date_patterns)


def _extract_user_text(
    message: str,
    conversation_history: list[dict[str, str]] | None,
) -> str:
    previous_messages = [
        item.get("content", "")
        for item in (conversation_history or [])
        if item.get("role") == "user"
    ]

    previous_messages.append(message)

    return " ".join(previous_messages)


def _is_supported_by_user(value: str | None, user_text: str) -> bool:
    if not value:
        return False

    normalized_text = user_text.casefold()
    normalized_value = value.casefold().strip()

    if normalized_value in normalized_text:
        return True

    words = re.findall(r"[а-яёa-z]{4,}", normalized_value)

    ignored_words = {
        "подготовка",
        "выполнение",
        "задание",
        "работа",
        "учебный",
        "учебная",
    }

    meaningful_words = [
        word for word in words if word not in ignored_words
    ]

    return all(
        word[:5] in normalized_text
        for word in meaningful_words
    )


def _normalize_task_subject(
    result: ExtractionResult,
    user_text: str,
) -> None:
    text = user_text.casefold()

    python_aliases = (
        r"\bpython\b",
        r"\bпитон\w*\b",
        r"\bпайто?н\w*\b",
    )

    if any(re.search(pattern, text) for pattern in python_aliases):
        result.task_subject = "Python"
        return

    math_analysis_aliases = (
        r"\bмат\s+анализ\w*\b",
        r"\bматематическ\w*\s+анализ\w*\b",
    )

    if any(
        re.search(pattern, text)
        for pattern in math_analysis_aliases
    ):
        result.task_subject = "Математический анализ"
        return

    if not _is_supported_by_user(result.task_subject, user_text):
        result.task_subject = None


def _normalize_task_title(
    result: ExtractionResult,
    user_text: str,
) -> None:
    if result.task_title and _is_supported_by_user(
        result.task_title,
        user_text,
    ):
        return

    patterns = (
        (r"\bконтрольн\w*\b", "Контрольная"),
        (r"\bэкзамен\w*\b", "Экзамен"),
        (r"\bзач[её]т\w*\b", "Зачёт"),
        (r"\bлабораторн\w*\b", "Лабораторная работа"),
        (r"\bкурсов\w*\b", "Курсовая работа"),
        (r"\bдомашн\w*\s+задан\w*\b", "Домашнее задание"),
    )

    for pattern, title in patterns:
        if re.search(pattern, user_text, flags=re.IGNORECASE):
            result.task_title = title
            return

    if not _is_supported_by_user(result.task_title, user_text):
        result.task_title = None


def _correct_event_weekday(
    result: ExtractionResult,
    message: str,
    current_datetime: datetime,
) -> None:
    target_date = _extract_weekday_date(message, current_datetime)

    if target_date is None:
        return

    if result.event_start is not None:
        result.event_start = result.event_start.replace(
            year=target_date.year,
            month=target_date.month,
            day=target_date.day,
        )

    if result.event_end is not None:
        result.event_end = result.event_end.replace(
            year=target_date.year,
            month=target_date.month,
            day=target_date.day,
        )


def extract_details(
    message: str,
    intent: IntentType,
    current_datetime: datetime,
    conversation_history: list[dict[str, str]] | None = None,
) -> ExtractionResult:
    if not isinstance(message, str) or not message.strip():
        raise ValueError("Message cannot be empty")

    message = message.strip()

    if len(message) > 2000:
        raise ValueError("Message cannot exceed 2000 characters")

    history = conversation_history or []

    history_data = json.dumps(
        history[-10:],
        ensure_ascii=False,
    )

    user_text = _extract_user_text(message, history)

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
        ExtractionResult,
        method="json_schema",
    )

    if intent == IntentType.ADD_TASK:
        instructions = """
        Извлеки информацию об учебном задании.

        Заполняй только поля:
        - task_title
        - task_subject
        - task_description
        - task_deadline
        - task_deadline_has_time
        - task_difficulty
        - task_daily_study_minutes
        - task_daily_study_time_unknown
        - task_difficulty_unknown

        Название и предмет должны опираться на информацию,
        которую пользователь действительно сообщил.

        Если пользователь пишет «контрольная по питону»,
        название задания — «Контрольная»,
        предмет — «Python».

        Распознавай естественные варианты названий предметов.

        Если пользователь назвал только дату дедлайна,
        не придумывай время.

        Если дата неизвестна, обязательно возвращай null.
        Никогда не используй дату 0000-01-01.

        task_deadline_has_time должно быть true только тогда,
        когда пользователь явно указал время сдачи.

        Сложность:
        - целое число от 1 до 5;
        - извлекай только если пользователь её указал.
        - task_difficulty_unknown = true, если пользователь отвечает,
          что не знает или не может оценить сложность.

        task_daily_study_minutes — количество времени в день,
        которое пользователь готов уделять именно этому заданию.
        Не путай его с общим дневным лимитом учёбы пользователя.
        Извлекай значение только если пользователь его сообщил.
        Например, ответ «примерно 4 часа» на вопрос о времени
        для текущего задания означает 240 минут.
        Если пользователь отвечает, что не знает, сколько времени
        уделять задаче, установи task_daily_study_time_unknown = true.
        Если он сообщает конкретное время, установи это значение
        в минутах и task_daily_study_time_unknown = false.
        Если пользователь отвечает одним числом на вопрос о дневной
        нагрузке, интерпретируй его как количество часов в день,
        когда контекст переписки ясно указывает на выбор нагрузки.

        Не заполняй поля события и цели.
        """

    elif intent == IntentType.UPDATE_SETTINGS:
        instructions = """
        Извлеки общие настройки планирования пользователя.

        Заполняй только:
        - daily_study_minutes
        - daily_start_time
        - daily_end_time

        daily_study_minutes:
        Общий максимальный объём учёбы в день для всех задач вместе.
        Это не лимит конкретного задания.

        daily_start_time:
        Время суток, раньше которого пользователь не готов
        начинать занятия. Возвращай в формате HH:MM.

        daily_end_time:
        Время, позже которого пользователь не готов
        заниматься. Возвращай в формате HH:MM.
        Например:
        - «до 19:00» — 19:00;
        - «до 9 вечера» — 21:00;
        - «до 22 часов» — 22:00;
        - «до полуночи» — 23:59.

        Переводи часы в минуты:
        2 часа = 120 минут.
        1,5 часа = 90 минут.
        30 минут = 30 минут.

        Не путай свободное время и время на учёбу.
        Если пользователь указал только одну настройку,
        остальные оставь пустыми.

        Не придумывай значения.
        Не заполняй поля задания и события.
        """

    elif intent == IntentType.ADD_EVENT:
        instructions = """
        Извлеки информацию о новом событии календаря.

        Заполняй только:
        - event_title
        - event_description
        - event_start
        - event_end
        - event_type

        Не используй слова «событие», «мероприятие»
        и «новое событие» в качестве названия.

        Название должно быть явно сообщено пользователем.
        Не придумывай тип события.

        Допустимые типы:
        university, study, personal, other.

        Не заполняй поля задания и цели.
        """

    elif intent == IntentType.UPDATE_EVENT:
        instructions = """
        Извлеки информацию для изменения существующего события.

        Заполняй:
        - target_title: название существующего события
        - target_date: исходная дата события, только если она указана
        - event_title: новое название, если пользователь хочет его изменить
        - event_description: новое описание, если оно указано
        - event_start: новое время начала
        - event_end: новое время окончания, если указано
        - event_type: новый тип, если указан

        Дата после слов «перенеси на» является новой датой,
        а не исходной датой события.

        Если пользователь не указал исходную дату,
        оставь target_date пустым.

        Если пользователь указал только новое время начала,
        не придумывай время окончания.

        Не заполняй поля задания.
        """

    elif intent == IntentType.DELETE_EVENT:
        instructions = """
        Извлеки информацию для удаления существующего события.

        Заполняй только:
        - target_title
        - target_date, если исходная дата явно указана.

        Не заполняй поля изменения события и задания.
        """

    else:
        instructions = """
        Извлеки только информацию, необходимую для операции.
        Не придумывай отсутствующие сведения.
        """

    result = structured_llm.invoke(
        f"""
        Ты — компонент извлечения данных приложения NeuroPlan.

        Текущая местная дата и время:
        {current_datetime.isoformat()}

        Намерение пользователя:
        {intent.value}

        Предыдущая переписка:
        {history_data}

        Последнее сообщение пользователя:
        {message}

        Инструкции для операции:
        {instructions}

        Общие правила:

        1. Используй историю только для понимания контекста
           и продолжения незавершённого диалога.
        2. Не выдавай предположения за факты.
        3. Не придумывай названия, предметы, даты и время.
        4. Если поле не подтверждается сообщениями пользователя,
           оставь его пустым.
        5. Все даты и время возвращай без часового пояса.
        6. Если пользователь отвечает на уточняющий вопрос,
           используй его ответ вместе с предыдущей информацией.
        7. Уточняющий вопрос формулируй на русском языке.
        8. Не выполняй операцию и не подтверждай её.

        Верни только структурированные данные.
        """
    )

    result.event_start = _make_local_naive(result.event_start)
    result.event_end = _make_local_naive(result.event_end)
    result.task_deadline = _make_local_naive(result.task_deadline)
    result.target_date = _make_local_naive(result.target_date)

    if intent == IntentType.ADD_TASK:
        _normalize_task_title(result, user_text)
        _normalize_task_subject(result, user_text)

        if not _has_explicit_date(user_text):
            result.task_deadline = None
            result.task_deadline_has_time = False
        else:
            month_date = _extract_month_date(
                user_text,
                current_datetime,
            )

            weekday_date = _extract_weekday_date(
                user_text,
                current_datetime,
            )

            if month_date is not None:
                result.task_deadline = month_date
            elif weekday_date is not None:
                result.task_deadline = weekday_date

            if result.task_deadline is not None:
                explicit_time = _extract_explicit_time(user_text)

                if explicit_time is not None:
                    result.task_deadline = result.task_deadline.replace(
                        hour=explicit_time[0],
                        minute=explicit_time[1],
                        second=0,
                        microsecond=0,
                    )
                    result.task_deadline_has_time = True
                else:
                    result.task_deadline = result.task_deadline.replace(
                        hour=0,
                        minute=0,
                        second=0,
                        microsecond=0,
                    )
                    result.task_deadline_has_time = False

    if intent == IntentType.UPDATE_SETTINGS:
        study_time = _extract_daily_study_minutes(user_text)
        start_time = _extract_daily_start_time(message)
        end_time = _extract_daily_end_time(message)

        result.daily_study_minutes = study_time
        result.daily_start_time = start_time
        result.daily_end_time = end_time

    if intent == IntentType.ADD_EVENT:
        if not result.event_title:
            result.event_title = _extract_short_event_title(message)

        _validate_event_title(
            result,
            message,
            conversation_history,
        )

        _correct_event_weekday(
            result,
            message,
            current_datetime,
        )

    return result