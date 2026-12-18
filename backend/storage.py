
import json
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from backend.models import (
    RecurringClass,
    Schedule,
    Task,
    UserSettings,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

T = TypeVar("T", bound=BaseModel)


def load_data(filename: str, model: type[T]) -> list[T] | T:
    path = DATA_DIR / filename

    if not path.exists():
        raise FileNotFoundError(
            f"Data file not found: {filename}"
        )

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid JSON in file: {filename}"
        ) from error

    try:
        if model in {Schedule, UserSettings}:
            return model.model_validate(data)

        if not isinstance(data, list):
            raise ValueError(
                f"Expected a list in file: {filename}"
            )

        return [
            model.model_validate(item)
            for item in data
        ]

    except ValidationError as error:
        raise ValueError(
            f"Invalid data in file: {filename}"
        ) from error


def save_data(
    filename: str,
    data: list[BaseModel] | BaseModel,
) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    path = DATA_DIR / filename

    if isinstance(data, list):
        json_data = [
            item.model_dump(mode="json")
            for item in data
        ]
    else:
        json_data = data.model_dump(mode="json")

    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(
                json_data,
                file,
                ensure_ascii=False,
                indent=4,
            )

        temporary_path.replace(path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            with suppress(OSError):
                temporary_path.unlink(missing_ok=True)


# Задания


def load_tasks() -> list[Task]:
    try:
        return load_data("tasks.json", Task)
    except FileNotFoundError:
        return []


def save_tasks(tasks: list[Task]) -> None:
    save_data("tasks.json", tasks)


# Календарь


def load_schedule() -> Schedule:
    try:
        return load_data("schedule.json", Schedule)
    except FileNotFoundError:
        return Schedule()


def save_schedule(schedule: Schedule) -> None:
    save_data("schedule.json", schedule)


# Постоянное расписание занятий


def load_recurring_classes() -> list[RecurringClass]:
    try:
        return load_data("study_schedule.json", RecurringClass)
    except FileNotFoundError:
        return []


def save_recurring_classes(
    classes: list[RecurringClass],
) -> None:
    save_data("study_schedule.json", classes)


# Настройки пользователя


def load_settings() -> UserSettings | None:
    try:
        return load_data("settings.json", UserSettings)
    except FileNotFoundError:
        return None


def save_settings(settings: UserSettings) -> None:
    save_data("settings.json", settings)
