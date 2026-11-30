from datetime import datetime, time
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Task(BaseModel):
    id: str
    title: str
    subject: str
    description: str
    deadline: datetime

    estimated_duration: int | None = Field(default=None, gt=0)
    difficulty: int | None = Field(default=None, ge=1, le=5)
    priority: Priority | None = None

    is_completed: bool = False

    @field_validator("id", "title", "subject", "description")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field cannot be empty")

        return value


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


class ScheduleEvent(BaseModel):
    task_id: str
    title: str
    start: datetime
    end: datetime

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end <= self.start:
            raise ValueError("Event end must be later than start")

        return self


class Schedule(BaseModel):
    events: list[ScheduleEvent] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=datetime.now)
