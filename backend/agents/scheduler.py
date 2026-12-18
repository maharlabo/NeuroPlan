from datetime import datetime, time, timedelta
from uuid import uuid4

from backend.models import (
    CalendarEvent,
    EventType,
    Priority,
    RecurringClass,
    Schedule,
    Task,
    TaskStatus,
    UserSettings,
)

DEFAULT_DAY_END = "22:00"
BREAK_MINUTES = 15

PRIORITY_ORDER = {
    Priority.HIGH: 0,
    Priority.MEDIUM: 1,
    Priority.LOW: 2,
}


def _to_local_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone().replace(tzinfo=None)

    return value


def _ceil_to_minute(value: datetime) -> datetime:
    """Round a time forward to minute precision without moving it earlier."""
    rounded = value.replace(second=0, microsecond=0)
    if value.second or value.microsecond:
        rounded += timedelta(minutes=1)
    return rounded


def _get_study_event_title(task: Task) -> str:
    title = task.title.strip()
    subject = task.subject.strip()

    subject_part = (
        ""
        if subject.casefold() in title.casefold()
        else f" по {subject}"
    )

    task_names = {
        "контрольная": "контрольной",
        "экзамен": "экзамену",
        "зачет": "зачету",
        "зачёт": "зачёту",
        "доклад": "докладу",
        "проект": "проекту",
        "реферат": "реферату",
        "курсовая": "курсовой работе",
        "лабораторная": "лабораторной работе",
        "эссе": "эссе",
    }

    normalized_title = title.casefold().rstrip()

    if normalized_title in task_names:
        return f"Подготовка к {task_names[normalized_title]}{subject_part}"

    return f"Подготовка: {title}{subject_part}"


def _build_day_slots(
    current_day,
    now: datetime,
    daily_start_time: str,
    daily_end_time: str,
) -> list[list[datetime]]:
    start = datetime.combine(
        current_day,
        time.fromisoformat(daily_start_time),
    )
    end = datetime.combine(
        current_day,
        time.fromisoformat(daily_end_time),
    )

    if end <= now:
        return []

    start = max(start, now)

    if start >= end:
        return []

    return [[start, end]]


def _remove_busy_intervals(
    slots: list[list[datetime]],
    busy_intervals: list[tuple[datetime, datetime]],
) -> list[list[datetime]]:
    free_slots = [[start, end] for start, end in slots]

    for busy_start, busy_end in sorted(busy_intervals):
        updated_slots = []

        for slot_start, slot_end in free_slots:
            if busy_end <= slot_start or busy_start >= slot_end:
                updated_slots.append([slot_start, slot_end])
                continue

            if busy_start > slot_start:
                updated_slots.append([slot_start, busy_start])

            if busy_end < slot_end:
                updated_slots.append([busy_end, slot_end])

        free_slots = updated_slots

    return free_slots


def _get_class_intervals(
    classes: list[RecurringClass],
    current_day,
) -> list[tuple[datetime, datetime]]:
    intervals = []

    for class_item in classes:
        if class_item.day_of_week != current_day.weekday():
            continue

        start = datetime.combine(
            current_day,
            time.fromisoformat(class_item.start_time),
        )
        end = datetime.combine(
            current_day,
            time.fromisoformat(class_item.end_time),
        )
        intervals.append((start, end))

    return intervals


def _get_event_intervals(
    events: list[CalendarEvent],
    current_day,
    exclude_study: bool = False,
) -> list[tuple[datetime, datetime]]:
    intervals = []

    for event in events:
        if exclude_study and event.type == EventType.STUDY:
            continue

        start = _to_local_naive(event.start)
        end = _to_local_naive(event.end)

        if start.date() == current_day:
            intervals.append((start, end))

    return intervals


def _get_duration(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds() // 60))


def _get_daily_study_duration(
    current_day,
    events: list[CalendarEvent],
) -> int:
    return sum(
        _get_duration(
            _to_local_naive(event.start),
            _to_local_naive(event.end),
        )
        for event in events
        if (
            event.type == EventType.STUDY
            and _to_local_naive(event.start).date() == current_day
        )
    )


def _get_task_daily_study_duration(
    task_id: str,
    current_day,
    events: list[CalendarEvent],
) -> int:
    return sum(
        _get_duration(
            _to_local_naive(event.start),
            _to_local_naive(event.end),
        )
        for event in events
        if (
            event.type == EventType.STUDY
            and event.task_id == task_id
            and _to_local_naive(event.start).date() == current_day
        )
    )


def _prepare_day_slots(
    current_day,
    now: datetime,
    recurring_classes: list[RecurringClass],
    existing_events: list[CalendarEvent],
    daily_start_time: str,
    daily_end_time: str,
    daily_commute_minutes: int,
    daily_rest_minutes: int,
) -> tuple[list[list[datetime]], int]:
    day_slots = _build_day_slots(
        current_day=current_day,
        now=now,
        daily_start_time=daily_start_time,
        daily_end_time=daily_end_time,
    )

    class_intervals = _get_class_intervals(
        classes=recurring_classes,
        current_day=current_day,
    )

    if class_intervals:
        first_class_start = min(start for start, _ in class_intervals)
        last_class_end = max(end for _, end in class_intervals)

        # Весь промежуток между первой и последней парой считаем
        # временем в университете: не планируем подготовку на переменах.
        class_intervals = [(first_class_start, last_class_end)]

        # Учитываем дорогу до первой пары.
        commute_cutoff = first_class_start - timedelta(
            minutes=daily_commute_minutes
        )
        class_intervals.append((commute_cutoff, first_class_start))

        if daily_rest_minutes > 0:
            rest_end = last_class_end + timedelta(
                minutes=daily_rest_minutes
            )
            class_intervals.append((last_class_end, rest_end))

    non_study_intervals = _get_event_intervals(
        events=existing_events,
        current_day=current_day,
        exclude_study=True,
    )

    base_slots = _remove_busy_intervals(
        slots=day_slots,
        busy_intervals=class_intervals + non_study_intervals,
    )

    available_minutes = sum(
        _get_duration(start, end)
        for start, end in base_slots
    )

    study_intervals = _get_event_intervals(
        events=existing_events,
        current_day=current_day,
    )

    free_slots = _remove_busy_intervals(
        slots=base_slots,
        busy_intervals=study_intervals,
    )

    return free_slots, available_minutes


def _allocate_on_day(
    task: Task,
    current_day,
    requested_minutes: int,
    slots_by_day: dict,
    daily_budgets: dict,
) -> int:
    if requested_minutes <= 0:
        return 0

    slots = slots_by_day.get(current_day, [])
    daily_remaining = daily_budgets.get(current_day, 0)
    allocated = 0
    slot_index = 0

    while (
        slot_index < len(slots)
        and allocated < requested_minutes
        and daily_remaining > 0
    ):
        slot_start, slot_end = slots[slot_index]
        slot_minutes = _get_duration(slot_start, slot_end)

        if slot_minutes <= 0:
            slot_index += 1
            continue

        duration = min(
            requested_minutes - allocated,
            daily_remaining,
            slot_minutes,
        )

        if duration <= 0:
            break

        event_end = slot_start + timedelta(minutes=duration)
        event = CalendarEvent(
            id=str(uuid4()),
            title=_get_study_event_title(task),
            description=f"Самостоятельная подготовка: {task.subject}",
            start=slot_start,
            end=event_end,
            type=EventType.STUDY,
            task_id=task.id,
        )

        # Store events in the shared list passed by the caller.
        slots_by_day.setdefault("_events", []).append(event)

        allocated += duration
        daily_remaining -= duration
        daily_budgets[current_day] = daily_remaining

        next_start = event_end + timedelta(minutes=BREAK_MINUTES)

        if next_start >= slot_end:
            slots.pop(slot_index)
        else:
            slots[slot_index][0] = next_start
            slot_index += 1

    return allocated


def _format_duration(minutes: int) -> str:
    hours, remaining = divmod(minutes, 60)

    if hours and remaining:
        return f"{hours} ч. {remaining} мин."
    if hours:
        return f"{hours} ч."
    return f"{remaining} мин."


def generate_schedule(
    tasks: list[Task],
    recurring_classes: list[RecurringClass],
    settings: UserSettings,
    existing_schedule: Schedule | None = None,
    now: datetime | None = None,
) -> Schedule:
    current_time = _ceil_to_minute(
        _to_local_naive(now if now is not None else datetime.now())
    )

    existing_events = (
        existing_schedule.events
        if existing_schedule is not None
        else []
    )

    daily_start_time = settings.daily_start_time or "08:00"
    daily_end_time = settings.daily_end_time or DEFAULT_DAY_END

    pending_tasks = []
    warnings = []
    has_unplannable_tasks = False

    for task in tasks:
        if task.status == TaskStatus.COMPLETED:
            continue

        if task.daily_study_target_minutes is None:
            has_unplannable_tasks = True
            warnings.append(
                f"Для задания «{task.title}» не указана желаемая "
                "дневная нагрузка; оно не включено в план."
            )
            continue

        deadline = _to_local_naive(task.deadline)
        last_study_day = deadline.date() - timedelta(days=1)

        if last_study_day < current_time.date():
            has_unplannable_tasks = True
            warnings.append(
                f"Для задания «{task.title}» нет доступных дней "
                "подготовки до даты события. День события не используется."
            )
            continue

        pending_tasks.append((task, deadline, last_study_day))

    if not pending_tasks:
        return Schedule(
            events=[],
            unallocated_minutes=0,
            is_feasible=not warnings,
            warnings=warnings,
        )

    pending_tasks.sort(
        key=lambda item: (
            item[1],
            PRIORITY_ORDER.get(item[0].priority, 1),
        )
    )

    last_study_day = max(item[2] for item in pending_tasks)
    days = []
    current_day = current_time.date()

    while current_day <= last_study_day:
        days.append(current_day)
        current_day += timedelta(days=1)

    slots_by_day = {}
    daily_budgets = {}

    for day in days:
        free_slots, available_minutes = _prepare_day_slots(
            current_day=day,
            now=current_time,
            recurring_classes=recurring_classes,
            existing_events=existing_events,
            daily_start_time=daily_start_time,
            daily_end_time=daily_end_time,
            daily_commute_minutes=settings.daily_commute_minutes,
            daily_rest_minutes=settings.daily_rest_minutes,
        )

        already_scheduled = _get_daily_study_duration(day, existing_events)
        daily_capacity = min(
            settings.daily_study_minutes,
            available_minutes,
        )

        slots_by_day[day] = free_slots
        daily_budgets[day] = max(
            0,
            daily_capacity - already_scheduled,
        )

    slots_by_day["_events"] = []
    task_day_actual = {}
    task_day_targets = {}
    task_deficits = {}

    # Первый проход: стараемся выполнить дневную цель каждой задачи.
    for task, deadline, last_day in pending_tasks:
        target = task.daily_study_target_minutes
        eligible_days = [
            day for day in days
            if current_time.date() <= day <= last_day
        ]

        task_deficits[task.id] = 0

        for day in eligible_days:
            already_done = _get_task_daily_study_duration(
                task.id,
                day,
                existing_events,
            )
            requested = max(0, target - already_done)
            allocated = _allocate_on_day(
                task=task,
                current_day=day,
                requested_minutes=requested,
                slots_by_day=slots_by_day,
                daily_budgets=daily_budgets,
            )

            actual = already_done + allocated
            task_day_actual[(task.id, day)] = actual
            task_day_targets[(task.id, day)] = target
            task_deficits[task.id] += max(0, target - actual)

    # Второй проход: переносим недостающие минуты на другие дни,
    # равномерно распределяя их по дням, где ещё есть место.
    for task, _, last_day in pending_tasks:
        deficit = task_deficits[task.id]
        if deficit <= 0:
            continue

        eligible_days = [
            day for day in days
            if current_time.date() <= day <= last_day
        ]

        while deficit > 0:
            candidate_days = [
                day for day in eligible_days
                if daily_budgets.get(day, 0) > 0
                and slots_by_day.get(day)
            ]

            if not candidate_days:
                break

            per_day_target = (
                deficit + len(candidate_days) - 1
            ) // len(candidate_days)

            progress = 0

            for day in candidate_days:
                amount = min(per_day_target, deficit)
                allocated = _allocate_on_day(
                    task=task,
                    current_day=day,
                    requested_minutes=amount,
                    slots_by_day=slots_by_day,
                    daily_budgets=daily_budgets,
                )
                deficit -= allocated
                progress += allocated
                task_day_actual[(task.id, day)] = (
                    task_day_actual.get((task.id, day), 0)
                    + allocated
                )

                if deficit <= 0:
                    break

            if progress == 0:
                break

        task_deficits[task.id] = deficit

    proposed_events = slots_by_day["_events"]
    proposed_events.sort(key=lambda event: event.start)

    total_unallocated = sum(task_deficits.values())

    for task, _, last_day in pending_tasks:
        for day in days:
            if day > last_day:
                continue

            target = task_day_targets.get((task.id, day))
            if target is None:
                continue

            actual = task_day_actual.get((task.id, day), 0)

            if actual < target:
                warnings.append(
                    f"{day.strftime('%d.%m.%Y')}: для задания "
                    f"«{task.title}» удалось выделить "
                    f"{_format_duration(actual)} вместо желаемых "
                    f"{_format_duration(target)}; недостающая нагрузка "
                    "перераспределялась на другие дни."
                )

        if task_deficits[task.id] > 0:
            warnings.append(
                f"Для задания «{task.title}» не удалось распределить "
                f"{_format_duration(task_deficits[task.id])} "
                "из желаемой нагрузки до даты события."
            )

    return Schedule(
        events=proposed_events,
        unallocated_minutes=total_unallocated,
        is_feasible=(
            total_unallocated == 0
            and not has_unplannable_tasks
        ),
        warnings=warnings,
    )
