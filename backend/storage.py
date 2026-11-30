import json
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from backend.models import Availability, Schedule, Task

DATA_DIR = Path(__file__).parent.parent / "data"

T = TypeVar("T", bound=BaseModel)


def load_data(filename: str, model: type[T]) -> list[T] | T:
    path = DATA_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Data file not found: {filename}")

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in file: {filename}") from error

    if model is Schedule:
        return model.model_validate(data)

    if not isinstance(data, list):
        raise ValueError(f"Expected a list in file: {filename}")

    try:
        return [model.model_validate(item) for item in data]

    except ValidationError as error:
        raise ValueError(f"Invalid data in file: {filename}") from error


def save_data(filename: str, data: list[BaseModel] | BaseModel) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    path = DATA_DIR / filename

    if isinstance(data, BaseModel):
        content = data.model_dump(mode="json")
    else:
        content = [item.model_dump(mode="json") for item in data]

    with path.open("w", encoding="utf-8") as file:
        json.dump(content, file, ensure_ascii=False, indent=4)


def load_tasks() -> list[Task]:
    return load_data("tasks.json", Task)


def save_tasks(tasks: list[Task]) -> None:
    save_data("tasks.json", tasks)


def load_availability() -> list[Availability]:
    return load_data("availability.json", Availability)


def save_availability(availability: list[Availability]) -> None:
    save_data("availability.json", availability)


def load_schedule() -> Schedule:
    return load_data("schedule.json", Schedule)


def save_schedule(schedule: Schedule) -> None:
    save_data("schedule.json", schedule)
