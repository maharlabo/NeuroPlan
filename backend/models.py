
from datetime import datetime, time
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TaskStatus(str, Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class EventType(str, Enum):
    UNIVERSITY = "university"
    STUDY = "study"
    PERSONAL = "personal"
    OTHER = "other"


class UserSettings(BaseModel):
    daily_study_minutes: int = Field(
        default=360,
        gt=0,
        le=1440,
    )
    daily_start_time: str | None = None
    daily_end_time: str | None = None
    daily_commute_minutes: int = Field(
        default=60,
        ge=0,
        le=1440,
    )
    daily_rest_minutes: int = Field(
        default=90,
        ge=0,
        le=1440,
    )

    @field_validator("daily_start_time", "daily_end_time")
    @classmethod
    def validate_daily_time(cls, value: str | None) -> str | None:
        if value is None:
            return None

        try:
            time.fromisoformat(value)
        except ValueError:
            raise ValueError("Time must be in HH:MM format")

        if len(value) != 5:
            raise ValueError("Time must be in HH:MM format")

        return value

    @model_validator(mode="after")
    def validate_daily_interval(self):
        if (
            self.daily_start_time is not None
            and self.daily_end_time is not None
        ):
            start = time.fromisoformat(self.daily_start_time)
            end = time.fromisoformat(self.daily_end_time)

            if end <= start:
                raise ValueError(
                    "Daily end time must be later than start time"
                )

        return self


class Task(BaseModel):
    id: str
    title: str
    subject: str
    description: str | None = None
    deadline: datetime

    difficulty: int | None = Field(default=None, ge=1, le=5)
    daily_study_target_minutes: int | None = Field(
        default=None,
        gt=0,
        le=1440,
    )
    priority: Priority | None = None
    status: TaskStatus = TaskStatus.NOT_STARTED

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_fields(cls, value):
        if not isinstance(value, dict):
            return value

        data = dict(value)
        old_daily_value = data.pop("daily_study_limit_minutes", None)
        legacy_target = data.pop("daily_study_minutes", None)
        data.pop("estimated_duration", None)

        if data.get("daily_study_target_minutes") is None:
            data["daily_study_target_minutes"] = (
                old_daily_value
                if old_daily_value is not None
                else legacy_target
            )

        old_completed = data.pop("is_completed", None)
        if old_completed is not None and "status" not in data:
            data["status"] = (
                TaskStatus.COMPLETED
                if old_completed
                else TaskStatus.NOT_STARTED
            )

        return data

    @property
    def is_completed(self) -> bool:
        return self.status == TaskStatus.COMPLETED

    @field_validator("id", "title", "subject")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field cannot be empty")

        return value


class RecurringClass(BaseModel):
    id: str
    title: str
    day_of_week: int = Field(ge=0, le=6)
    start_time: str
    end_time: str
    location: str | None = None
    leader: str | None = None

    @field_validator("id", "title")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field cannot be empty")

        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time(cls, value: str) -> str:
        try:
            time.fromisoformat(value)
        except ValueError:
            raise ValueError("Time must be in HH:MM format")

        if len(value) != 5:
            raise ValueError("Time must be in HH:MM format")

        return value

    @model_validator(mode="after")
    def validate_interval(self):
        start = time.fromisoformat(self.start_time)
        end = time.fromisoformat(self.end_time)

        if end <= start:
            raise ValueError("End time must be later than start time")

        return self


class Availability(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    start_time: str
    end_time: str

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time(cls, value: str) -> str:
        try:
            time.fromisoformat(value)
        except ValueError:
            raise ValueError("Time must be in HH:MM format")

        if len(value) != 5:
            raise ValueError("Time must be in HH:MM format")

        return value

    @model_validator(mode="after")
    def validate_interval(self):
        start = time.fromisoformat(self.start_time)
        end = time.fromisoformat(self.end_time)

        if end <= start:
            raise ValueError("End time must be later than start time")

        return self


class CalendarEvent(BaseModel):
    id: str
    title: str
    description: str | None = None
    start: datetime
    end: datetime
    type: EventType
    task_id: str | None = None

    @field_validator("id", "title")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field cannot be empty")

        return value

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end <= self.start:
            raise ValueError("Event end must be later than start")

        return self


class Schedule(BaseModel):
    events: list[CalendarEvent] = Field(default_factory=list)
    unallocated_minutes: int = Field(default=0, ge=0)
    is_feasible: bool = True
    warnings: list[str] = Field(default_factory=list)