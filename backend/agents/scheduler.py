from datetime import datetime, timedelta

from backend.models import (
    Availability,
    Priority,
    Schedule,
    ScheduleEvent,
    Task,
)

SESSION_MAX_MINUTES = 90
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


def _build_free_slots(
    availability: list[Availability],
    start_date: datetime,
    end_date: datetime,
    now: datetime,
) -> list[list[datetime]]:

    slots = []
    current_day = start_date.date()

    while current_day <= end_date.date():
        for item in availability:
            if item.day_of_week != current_day.weekday():
                continue

            start_time = datetime.strptime(item.start_time, "%H:%M").time()

            end_time = datetime.strptime(item.end_time, "%H:%M").time()

            if end_time <= start_time:
                raise ValueError(
                    "Availability end_time must be later than start_time"
                )

            slot_start = datetime.combine(current_day, start_time)
            slot_end = datetime.combine(current_day, end_time)

            if slot_end <= now:
                continue

            slot_start = max(slot_start, now)

            slots.append([slot_start, slot_end])

        current_day += timedelta(days=1)

    slots.sort(key=lambda slot: slot[0])

    # Объединяем пересекающиеся интервалы.
    merged_slots = []

    for start, end in slots:
        if merged_slots and start <= merged_slots[-1][1]:
            merged_slots[-1][1] = max(merged_slots[-1][1], end)
        else:
            merged_slots.append([start, end])

    return merged_slots


def generate_schedule(
    tasks: list[Task],
    availability: list[Availability],
    now: datetime | None = None,
) -> Schedule:

    current_time = _to_local_naive(
        now if now is not None else datetime.now()
    ).replace(second=0, microsecond=0)

    pending_tasks = []

    for task in tasks:
        if task.is_completed:
            continue

        if task.estimated_duration is None:
            continue

        if task.estimated_duration <= 0:
            continue

        deadline = _to_local_naive(task.deadline)

        if deadline <= current_time:
            continue

        pending_tasks.append((task, deadline))

    if not pending_tasks:
        return Schedule()

    # Сначала ближайшие дедлайны, затем приоритет.
    pending_tasks.sort(
        key=lambda item: (
            item[1],
            PRIORITY_ORDER.get(item[0].priority, 1),
        )
    )

    last_deadline = max(deadline for _, deadline in pending_tasks)

    slots = _build_free_slots(
        availability,
        current_time,
        last_deadline,
        current_time,
    )

    events = []

    for task, deadline in pending_tasks:
        remaining_minutes = task.estimated_duration
        slot_index = 0

        while remaining_minutes > 0 and slot_index < len(slots):
            slot_start, slot_end = slots[slot_index]

            if slot_start >= deadline:
                break

            available_end = min(slot_end, deadline)

            available_minutes = int(
                (available_end - slot_start).total_seconds() // 60
            )

            if available_minutes <= 0:
                slot_index += 1
                continue

            duration = min(
                remaining_minutes,
                SESSION_MAX_MINUTES,
                available_minutes,
            )

            event_end = slot_start + timedelta(minutes=duration)

            events.append(
                ScheduleEvent(
                    task_id=task.id,
                    title=task.title,
                    start=slot_start,
                    end=event_end,
                )
            )

            remaining_minutes -= duration

            # Оставляем перерыв между рабочими блоками.
            next_start = event_end + timedelta(minutes=BREAK_MINUTES)

            if next_start >= slot_end or next_start >= deadline:
                slots.pop(slot_index)
            else:
                slots[slot_index][0] = next_start

                if remaining_minutes == 0:
                    slot_index += 1

    events.sort(key=lambda event: event.start)

    return Schedule(events=events)
