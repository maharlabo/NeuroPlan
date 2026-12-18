
from datetime import datetime

from backend.agents.reviewer import review_schedule
from backend.graph import run_assistant
from backend.models import (
    CalendarEvent,
    EventType,
    RecurringClass,
    Schedule,
    Task,
    UserSettings,
)
from backend.storage import (
    load_recurring_classes,
    load_schedule,
    load_settings,
    load_tasks,
    save_recurring_classes,
    save_schedule,
    save_settings,
    save_tasks,
)

# Задания


def get_tasks() -> list[Task]:
    return load_tasks()


def add_task(task: Task) -> None:
    tasks = load_tasks()

    if any(item.id == task.id for item in tasks):
        raise ValueError(
            f"Task with id '{task.id}' already exists"
        )

    tasks.append(task)
    save_tasks(tasks)


def update_task(updated_task: Task) -> None:
    tasks = load_tasks()

    for index, task in enumerate(tasks):
        if task.id == updated_task.id:
            tasks[index] = updated_task
            save_tasks(tasks)
            return

    raise ValueError(
        f"Task with id '{updated_task.id}' not found"
    )


def _save_task_changes(
    tasks: list[Task],
    schedule: Schedule,
    previous_tasks: list[Task],
    previous_schedule: Schedule,
    settings: UserSettings | None = None,
) -> None:
    save_tasks(tasks)
    schedule_saved = False
    try:
        save_schedule(schedule)
        schedule_saved = True
        if settings is not None:
            save_settings(settings)
    except Exception:
        try:
            if schedule_saved:
                save_schedule(previous_schedule)
            save_tasks(previous_tasks)
        except Exception as rollback_error:
            raise RuntimeError(
                "Не удалось восстановить предыдущие данные. "
                "Проверьте задания, расписание и настройки."
            ) from rollback_error
        raise


def delete_task(task_id: str) -> None:
    tasks = load_tasks()

    for index, task in enumerate(tasks):
        if task.id == task_id:
            schedule = load_schedule()
            updated_tasks = tasks[:index] + tasks[index + 1:]
            updated_schedule = schedule.model_copy(
                update={
                    "events": [
                        event for event in schedule.events
                        if event.task_id != task_id
                    ]
                }
            )
            _save_task_changes(
                updated_tasks, updated_schedule, tasks, schedule
            )

            return

    raise ValueError(
        f"Task with id '{task_id}' not found"
    )


# Настройки пользователя


def get_settings() -> UserSettings | None:
    return load_settings()


def update_settings(settings: UserSettings) -> None:
    save_settings(settings)


# Постоянное расписание занятий


def get_recurring_classes() -> list[RecurringClass]:
    return load_recurring_classes()


def _check_recurring_class_conflicts(
    classes: list[RecurringClass],
) -> None:
    def to_minutes(value: str) -> int:
        hours, minutes = map(int, value.split(":"))
        return hours * 60 + minutes

    for index, first_class in enumerate(classes):
        for second_class in classes[index + 1:]:
            if first_class.day_of_week != second_class.day_of_week:
                continue

            first_start = to_minutes(first_class.start_time)
            first_end = to_minutes(first_class.end_time)
            second_start = to_minutes(second_class.start_time)
            second_end = to_minutes(second_class.end_time)

            if (
                first_start < second_end
                and second_start < first_end
            ):
                raise ValueError(
                    f"Classes '{first_class.title}' and "
                    f"'{second_class.title}' overlap"
                )


def update_recurring_classes(
    classes: list[RecurringClass],
) -> None:
    class_ids = [item.id for item in classes]

    if len(class_ids) != len(set(class_ids)):
        raise ValueError("Duplicate class ids")

    _check_recurring_class_conflicts(classes)
    save_recurring_classes(classes)


def add_recurring_class(class_item: RecurringClass) -> None:
    classes = load_recurring_classes()

    if any(item.id == class_item.id for item in classes):
        raise ValueError(
            f"Class with id '{class_item.id}' already exists"
        )

    updated_classes = [*classes, class_item]
    update_recurring_classes(updated_classes)


def update_recurring_class(
    updated_class: RecurringClass,
) -> None:
    classes = load_recurring_classes()

    for index, class_item in enumerate(classes):
        if class_item.id == updated_class.id:
            classes[index] = updated_class
            update_recurring_classes(classes)
            return

    raise ValueError(
        f"Class with id '{updated_class.id}' not found"
    )


def delete_recurring_class(class_id: str) -> None:
    classes = load_recurring_classes()

    for index, class_item in enumerate(classes):
        if class_item.id == class_id:
            classes.pop(index)
            save_recurring_classes(classes)
            return

    raise ValueError(
        f"Class with id '{class_id}' not found"
    )


# Календарь


def get_schedule() -> Schedule:
    return load_schedule()


def get_events() -> list[CalendarEvent]:
    return load_schedule().events


def _check_event_conflicts(
    new_events: list[CalendarEvent],
    existing_events: list[CalendarEvent],
) -> None:

    def normalize_time(value: datetime) -> datetime:
        if value.tzinfo is not None:
            return value.replace(tzinfo=None)

        return value

    def check_pair(
        first_event: CalendarEvent,
        second_event: CalendarEvent,
    ) -> None:
        first_start = normalize_time(first_event.start)
        first_end = normalize_time(first_event.end)
        second_start = normalize_time(second_event.start)
        second_end = normalize_time(second_event.end)

        if (
            first_start < second_end
            and second_start < first_end
        ):
            raise ValueError(
                f"Events '{first_event.title}' and "
                f"'{second_event.title}' overlap"
            )

    for new_event in new_events:
        for existing_event in existing_events:
            check_pair(new_event, existing_event)

    for index, event in enumerate(new_events):
        for other_event in new_events[index + 1:]:
            check_pair(event, other_event)


def add_event(event: CalendarEvent) -> None:
    schedule = load_schedule()

    if any(item.id == event.id for item in schedule.events):
        raise ValueError(
            f"Event with id '{event.id}' already exists"
        )

    if event.task_id is not None:
        tasks = load_tasks()

        if not any(task.id == event.task_id for task in tasks):
            raise ValueError(
                f"Task with id '{event.task_id}' not found"
            )

    _check_event_conflicts(
        [event],
        schedule.events,
    )

    schedule.events.append(event)
    save_schedule(schedule)


def update_event(updated_event: CalendarEvent) -> None:
    schedule = load_schedule()

    for index, event in enumerate(schedule.events):
        if event.id == updated_event.id:

            if updated_event.task_id is not None:
                tasks = load_tasks()

                if not any(
                    task.id == updated_event.task_id
                    for task in tasks
                ):
                    raise ValueError(
                        f"Task with id '{updated_event.task_id}' not found"
                    )

            other_events = [
                item
                for item in schedule.events
                if item.id != updated_event.id
            ]

            _check_event_conflicts(
                [updated_event],
                other_events,
            )

            schedule.events[index] = updated_event
            save_schedule(schedule)
            return

    raise ValueError(
        f"Event with id '{updated_event.id}' not found"
    )


def delete_event(event_id: str) -> None:
    schedule = load_schedule()

    for index, event in enumerate(schedule.events):
        if event.id == event_id:
            schedule.events.pop(index)
            save_schedule(schedule)
            return

    raise ValueError(
        f"Event with id '{event_id}' not found"
    )


# Применение подтверждённых операций


def apply_operation(operation: dict) -> None:
    if not isinstance(operation, dict):
        raise ValueError("Invalid operation")

    operation_type = operation.get("type")

    if operation_type == "add_event":
        event = CalendarEvent.model_validate(
            operation.get("event")
        )

        add_event(event)
        return

    if operation_type == "update_event":
        event = CalendarEvent.model_validate(
            operation.get("event")
        )

        update_event(event)
        return

    if operation_type == "delete_event":
        event_id = operation.get("event_id")

        if not isinstance(event_id, str) or not event_id:
            raise ValueError("Invalid event id")

        delete_event(event_id)
        return

    if operation_type == "add_task":
        task = Task.model_validate(
            operation.get("task")
        )

        events = [
            CalendarEvent.model_validate(item)
            for item in operation.get("events", [])
        ]

        settings_data = operation.get("settings")

        settings = (
            UserSettings.model_validate(settings_data)
            if settings_data is not None
            else None
        )

        tasks = load_tasks()
        schedule = load_schedule()

        if any(item.id == task.id for item in tasks):
            raise ValueError(
                f"Task with id '{task.id}' already exists"
            )

        event_ids = [event.id for event in events]

        if len(event_ids) != len(set(event_ids)):
            raise ValueError(
                "Duplicate event ids in proposed schedule"
            )

        existing_event_ids = {
            event.id
            for event in schedule.events
        }

        if any(
            event_id in existing_event_ids
            for event_id in event_ids
        ):
            raise ValueError(
                "An event with this id already exists"
            )

        known_task_ids = {item.id for item in tasks}
        known_task_ids.add(task.id)

        for event in events:
            if event.task_id not in known_task_ids:
                raise ValueError(
                    "Proposed event references an unknown task"
                )
            if event.task_id != task.id or event.type != EventType.STUDY:
                raise ValueError(
                    "План содержит блок другого задания. "
                    "Сформируйте план заново."
                )

        _check_event_conflicts(
            events,
            schedule.events,
        )

        if events:
            current_settings = settings or load_settings() or UserSettings()
            review = review_schedule(
                tasks=[*tasks, task],
                proposed_schedule=Schedule(events=events),
                existing_schedule=schedule,
                settings=current_settings,
            )
            if not review.is_valid:
                raise ValueError(" ".join(review.issues))

        updated_schedule = schedule.model_copy(
            update={"events": [*schedule.events, *events]}
        )
        _save_task_changes(
            [*tasks, task], updated_schedule, tasks, schedule, settings
        )

        return

    if operation_type == "update_settings":
        settings = UserSettings.model_validate(
            operation.get("settings")
        )

        save_settings(settings)
        return

    raise ValueError(
        f"Unsupported operation type: {operation_type}"
    )


# Работа ИИ-помощника


def process_message(
    message: str,
    conversation_history: list[dict[str, str]] | None = None,
    pending_operation: dict | None = None,
    draft_intent: dict | None = None,
    now: datetime | None = None,
    mode: str = "conversation",
) -> dict:

    result = run_assistant(
        message=message,
        tasks=load_tasks(),
        recurring_classes=load_recurring_classes(),
        schedule=load_schedule(),
        settings=load_settings(),
        now=now,
        conversation_history=conversation_history,
        pending_operation=pending_operation,
        draft_intent=draft_intent,
        mode=mode,
    )

    new_pending_operation = (
        result.get("proposed_operation")
        or result.get("pending_operation")
    )

    new_draft_intent = result.get("draft_intent")
    confirmed_operation = result.get("confirmed_operation")
    new_mode = result.get("mode", "conversation")

    if confirmed_operation is not None:
        try:
            apply_operation(confirmed_operation)

            result["response"] = (
                "Готово! Изменения сохранены."
            )

            new_pending_operation = None
            new_draft_intent = None
            new_mode = "conversation"

        except Exception as error:
            result["response"] = (
                "Не удалось сохранить изменения: "
                f"{error}"
            )

            new_pending_operation = confirmed_operation
            new_draft_intent = None
            new_mode = "work"

    if result.get("cancelled"):
        new_pending_operation = None
        new_draft_intent = None
        new_mode = "conversation"

    result["pending_operation"] = new_pending_operation
    result["draft_intent"] = new_draft_intent
    result["mode"] = new_mode

    return result
