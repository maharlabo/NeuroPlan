from datetime import datetime, timedelta

from pydantic import BaseModel, Field

from backend.agents.scheduler import study_minutes_on_day
from backend.models import EventType, Schedule, Task, UserSettings


class ReviewResult(BaseModel):
    is_valid: bool
    summary: str
    issues: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


def _to_local_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone().replace(tzinfo=None)

    return value


def _check_schedule(
    tasks: list[Task],
    proposed_schedule: Schedule,
    existing_schedule: Schedule | None = None,
    settings: UserSettings | None = None,
) -> tuple[list[str], list[str]]:

    issues = []
    recommendations = []

    existing_events = (
        existing_schedule.events
        if existing_schedule is not None
        else []
    )

    existing_ids = {
        event.id
        for event in existing_events
    }

    proposed_events = proposed_schedule.events

    # Убираем дубликаты по ID.
    all_events_by_id = {
        event.id: event
        for event in existing_events
    }

    all_events_by_id.update({
        event.id: event
        for event in proposed_events
    })

    all_events = list(all_events_by_id.values())

    # Новые события — те, которых ещё не было
    # в исходном расписании.
    new_event_ids = {
        event.id
        for event in proposed_events
        if event.id not in existing_ids
    }

    tasks_by_id = {
        task.id: task
        for task in tasks
    }

    if settings is not None:
        new_study_events = [
            event for event in proposed_events
            if event.id in new_event_ids and event.type == EventType.STUDY
        ]
        affected = set()
        for event in new_study_events:
            day = _to_local_naive(event.start).date()
            last_day = (
                _to_local_naive(event.end) - timedelta(microseconds=1)
            ).date()
            while day <= last_day:
                affected.add((day, event.task_id))
                day += timedelta(days=1)

        all_study_events = existing_events + new_study_events
        for day in sorted({day for day, _ in affected}):
            if study_minutes_on_day(day, all_study_events) > (
                settings.daily_study_minutes
            ):
                issues.append(
                    f"{day:%d.%m.%Y}: превышен общий дневной лимит учёбы."
                )
        for day, task_id in sorted(affected, key=lambda item: (item[0],
                                                               item[1] or "")):
            task = tasks_by_id.get(task_id)
            if task is None or task.daily_study_target_minutes is None:
                continue
            if study_minutes_on_day(day, all_study_events, task_id) > (
                task.daily_study_target_minutes
            ):
                issues.append(
                    f"{day:%d.%m.%Y}: превышен дневной лимит "
                    f"задания «{task.title}»."
                )

    tasks_by_id = {
        task.id: task
        for task in tasks
    }

    for event in all_events:
        start = _to_local_naive(event.start)
        end = _to_local_naive(event.end)

        if event.id in new_event_ids and end <= start:
            issues.append(
                f"У события «{event.title}» некорректный временной интервал."
            )
            continue

        if event.task_id is None:
            continue

        task = tasks_by_id.get(event.task_id)

        if task is None:
            if event.id in new_event_ids:
                issues.append(
                    f"Событие «{event.title}» связано с "
                    "несуществующим заданием."
                )
            continue

        if event.id in new_event_ids:
            deadline = _to_local_naive(task.deadline)

            if end > deadline:
                issues.append(
                    f"Учебный блок «{event.title}» выходит "
                    f"за срок сдачи задания «{task.title}»."
                )

    # Проверяем пересечения только между парами,
    # в которых хотя бы одно событие является новым.
    sorted_events = sorted(
        all_events,
        key=lambda event: _to_local_naive(event.start),
    )

    for index, event in enumerate(sorted_events):
        event_start = _to_local_naive(event.start)
        event_end = _to_local_naive(event.end)

        if event_end <= event_start:
            continue

        for other_event in sorted_events[index + 1:]:
            other_start = _to_local_naive(other_event.start)
            other_end = _to_local_naive(other_event.end)

            if other_start >= event_end:
                break

            if other_end <= other_start:
                continue

            if (
                event.id not in new_event_ids
                and other_event.id not in new_event_ids
            ):
                continue

            issues.append(
                f"События «{event.title}» и "
                f"«{other_event.title}» пересекаются."
            )

    return (
        list(dict.fromkeys(issues)),
        list(dict.fromkeys(recommendations)),
    )


def review_schedule(
    tasks: list[Task],
    proposed_schedule: Schedule,
    existing_schedule: Schedule | None = None,
    settings: UserSettings | None = None,
) -> ReviewResult:

    issues, recommendations = _check_schedule(
        tasks=tasks,
        proposed_schedule=proposed_schedule,
        existing_schedule=existing_schedule,
        settings=settings,
    )

    if issues:
        summary = (
            "При проверке расписания обнаружены проблемы. "
            "Перед сохранением необходимо их исправить."
        )
    elif recommendations:
        summary = (
            "Критических конфликтов в расписании не обнаружено. "
            "Есть замечания по распределению учебного времени."
        )
    else:
        summary = (
            "Расписание прошло автоматическую проверку. "
            "Пересечений и нарушений дедлайнов не обнаружено."
        )

    return ReviewResult(
        is_valid=not issues,
        summary=summary,
        issues=issues,
        recommendations=recommendations,
    )
