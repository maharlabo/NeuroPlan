import json
import os
from datetime import datetime

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from backend.models import Schedule, Task

load_dotenv()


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
    schedule: Schedule,
) -> list[str]:

    issues = []

    tasks_by_id = {task.id: task for task in tasks}

    scheduled_duration = {}

    sorted_events = sorted(
        schedule.events,
        key=lambda event: event.start,
    )

    # Проверяем каждое событие.
    for event in sorted_events:
        if event.task_id not in tasks_by_id:
            issues.append(
                f"Event '{event.title}' references a nonexistent task."
            )
            continue

        task = tasks_by_id[event.task_id]

        if task.is_completed:
            issues.append(
                f"Completed task '{task.title}' has scheduled events."
            )

        start = _to_local_naive(event.start)
        end = _to_local_naive(event.end)
        deadline = _to_local_naive(task.deadline)

        if end <= start:
            issues.append(
                f"Event '{event.title}' has an invalid time interval."
            )
            continue

        if end > deadline:
            issues.append(
                f"Event '{event.title}' exceeds the deadline "
                f"of task '{task.title}'."
            )

        duration = int((end - start).total_seconds() // 60)

        scheduled_duration[event.task_id] = (
            scheduled_duration.get(event.task_id, 0) + duration
        )

    # Проверяем пересечения событий.
    for index, event in enumerate(sorted_events):
        for other_event in sorted_events[index + 1 :]:
            event_end = _to_local_naive(event.end)
            other_start = _to_local_naive(other_event.start)

            if other_start >= event_end:
                break

            issues.append(
                f"Events '{event.title}' and '{other_event.title}' overlap."
            )

    # Проверяем полноту распределения заданий.
    for task in tasks:
        if task.is_completed:
            continue

        if task.estimated_duration is None:
            continue

        actual_duration = scheduled_duration.get(task.id, 0)

        if actual_duration < task.estimated_duration:
            missing = task.estimated_duration - actual_duration

            issues.append(
                f"Task '{task.title}' is missing "
                f"{missing} minutes of scheduled time."
            )

        elif actual_duration > task.estimated_duration:
            extra = actual_duration - task.estimated_duration

            issues.append(
                f"Task '{task.title}' has {extra} extra scheduled minutes."
            )

    return issues


def review_schedule(
    tasks: list[Task],
    schedule: Schedule,
) -> ReviewResult:

    deterministic_issues = _check_schedule(
        tasks,
        schedule,
    )

    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    llm = ChatOllama(model="qwen2.5:3b", base_url=ollama_url, temperature=0)

    structured_llm = llm.with_structured_output(
        ReviewResult, method="json_schema"
    )

    tasks_data = [
        {
            "id": task.id,
            "title": task.title,
            "deadline": task.deadline.isoformat(),
            "estimated_duration": task.estimated_duration,
            "priority": (task.priority.value if task.priority else None),
            "is_completed": task.is_completed,
        }
        for task in tasks
    ]

    events_data = [
        {
            "task_id": event.task_id,
            "title": event.title,
            "start": event.start.isoformat(),
            "end": event.end.isoformat(),
        }
        for event in schedule.events
    ]

    result = structured_llm.invoke(
        f"""
        You are a schedule reviewer for a student planning application.

        Review the generated study schedule.

        Tasks:
        {json.dumps(tasks_data, ensure_ascii=False)}

        Schedule:
        {json.dumps(events_data, ensure_ascii=False)}

        Problems already detected by the Python validation:
        {json.dumps(deterministic_issues, ensure_ascii=False)}

        Evaluate the schedule's realism and usefulness.

        Consider:
        1. Whether the study workload is realistic.
        2. Whether the distribution of tasks is reasonable.
        3. Whether the schedule could be improved.

        Do not ignore the problems detected by Python.
        Do not invent problems that are not supported by the data.

        Return:
        - is_valid: whether the schedule is acceptable
        - summary: a short overall assessment
        - issues: additional problems found
        - recommendations: suggestions for improvement
        """
    )

    all_issues = list(dict.fromkeys(deterministic_issues + result.issues))

    return ReviewResult(
        is_valid=result.is_valid and not deterministic_issues,
        summary=result.summary,
        issues=all_issues,
        recommendations=result.recommendations,
    )
