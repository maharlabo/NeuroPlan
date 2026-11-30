from backend.agents.assistant import answer_question
from backend.agents.reviewer import ReviewResult
from backend.graph import run_planner
from backend.models import Availability, Schedule, Task
from backend.storage import (
    load_availability,
    load_schedule,
    load_tasks,
    save_availability,
    save_schedule,
    save_tasks,
)


def get_tasks() -> list[Task]:
    return load_tasks()


def add_task(task: Task) -> None:
    tasks = load_tasks()

    if any(item.id == task.id for item in tasks):
        raise ValueError(f"Task with id '{task.id}' already exists")

    tasks.append(task)
    save_tasks(tasks)


def update_task(updated_task: Task) -> None:
    tasks = load_tasks()

    for index, task in enumerate(tasks):
        if task.id == updated_task.id:
            tasks[index] = updated_task
            save_tasks(tasks)

            schedule = load_schedule()
            schedule.events = [
                event
                for event in schedule.events
                if event.task_id != updated_task.id
            ]
            save_schedule(schedule)

            return

    raise ValueError(f"Task with id '{updated_task.id}' not found")


def delete_task(task_id: str) -> None:
    tasks = load_tasks()

    for index, task in enumerate(tasks):
        if task.id == task_id:
            tasks.pop(index)
            save_tasks(tasks)

            schedule = load_schedule()
            schedule.events = [
                event for event in schedule.events if event.task_id != task_id
            ]
            save_schedule(schedule)

            return

    raise ValueError(f"Task with id '{task_id}' not found")


def get_availability() -> list[Availability]:
    return load_availability()


def update_availability(
    availability: list[Availability],
) -> None:
    save_availability(availability)


def get_schedule() -> Schedule:
    return load_schedule()


def generate_plan() -> tuple[Schedule, ReviewResult]:
    tasks = load_tasks()
    availability = load_availability()

    result = run_planner(
        tasks=tasks,
        availability=availability,
    )

    analyzed_tasks = result["tasks"]
    schedule = result["schedule"]
    review = result["review"]

    if schedule is None or review is None:
        raise RuntimeError("Planner did not return a complete result")

    save_tasks(analyzed_tasks)
    save_schedule(schedule)

    return schedule, review


def ask_assistant(question: str) -> str:
    tasks = load_tasks()
    schedule = load_schedule()

    return answer_question(
        question=question,
        tasks=tasks,
        schedule=schedule,
    )
