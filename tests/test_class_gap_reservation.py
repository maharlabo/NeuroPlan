from datetime import date, datetime

from backend.agents.scheduler import _prepare_day_slots
from backend.models import RecurringClass


def test_no_study_blocks_between_classes():
    current_day = date(2026, 12, 2)  # Wednesday
    classes = [
        RecurringClass(
            id="class-1",
            title="Лекция",
            day_of_week=2,
            start_time="13:00",
            end_time="14:30",
        ),
        RecurringClass(
            id="class-2",
            title="Практика",
            day_of_week=2,
            start_time="14:45",
            end_time="16:15",
        ),
    ]

    slots, _ = _prepare_day_slots(
        current_day=current_day,
        now=datetime(2026, 12, 2, 8, 0),
        recurring_classes=classes,
        existing_events=[],
        daily_start_time="12:00",
        daily_end_time="23:59",
        daily_commute_minutes=90,
        daily_rest_minutes=120,
    )

    assert slots == [[
        datetime(2026, 12, 2, 18, 15),
        datetime(2026, 12, 2, 23, 59),
    ]]
