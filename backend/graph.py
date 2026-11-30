from datetime import datetime
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from backend.agents.analyzer import analyze_task
from backend.agents.reviewer import ReviewResult, review_schedule
from backend.agents.scheduler import generate_schedule
from backend.models import Availability, Schedule, Task


class PlannerState(TypedDict):
    tasks: list[Task]
    availability: list[Availability]
    now: datetime | None
    schedule: Schedule | None
    review: ReviewResult | None


def analyze_tasks_node(state: PlannerState) -> dict:
    analyzed_tasks = []

    for task in state["tasks"]:
        if task.is_completed:
            analyzed_tasks.append(task)
            continue

        if (
            task.difficulty is None
            or task.estimated_duration is None
            or task.priority is None
        ):
            task = analyze_task(task.model_copy())

        analyzed_tasks.append(task)

    return {"tasks": analyzed_tasks}


def generate_schedule_node(state: PlannerState) -> dict:
    schedule = generate_schedule(
        tasks=state["tasks"],
        availability=state["availability"],
        now=state["now"],
    )

    return {"schedule": schedule}


def review_schedule_node(state: PlannerState) -> dict:
    schedule = state["schedule"]

    if schedule is None:
        raise RuntimeError("Schedule was not generated")

    review = review_schedule(
        tasks=state["tasks"],
        schedule=schedule,
    )

    return {"review": review}


workflow = StateGraph(PlannerState)

workflow.add_node("analyze_tasks", analyze_tasks_node)
workflow.add_node("generate_schedule", generate_schedule_node)
workflow.add_node("review_schedule", review_schedule_node)

workflow.add_edge(START, "analyze_tasks")
workflow.add_edge("analyze_tasks", "generate_schedule")
workflow.add_edge("generate_schedule", "review_schedule")
workflow.add_edge("review_schedule", END)

planner = workflow.compile()


def run_planner(
    tasks: list[Task],
    availability: list[Availability],
    now: datetime | None = None,
) -> PlannerState:

    return planner.invoke(
        {
            "tasks": tasks,
            "availability": availability,
            "now": now,
            "schedule": None,
            "review": None,
        }
    )
