from datetime import datetime

from backend import storage
from backend.agents.reviewer import review_schedule
from backend.agents.scheduler import generate_schedule
from backend.models import Priority, Task, UserSettings


def test_planning_review_and_storage_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    task = Task(
        id="integration-task",
        title="Лабораторная работа",
        subject="Python",
        deadline=datetime(2026, 12, 4, 18),
        daily_study_target_minutes=60,
        priority=Priority.HIGH,
    )
    settings = UserSettings(
        daily_study_minutes=120,
        daily_start_time="08:00",
        daily_end_time="22:00",
        daily_commute_minutes=0,
        daily_rest_minutes=30,
    )

    storage.save_tasks([task])
    schedule = generate_schedule(
        tasks=storage.load_tasks(),
        recurring_classes=storage.load_recurring_classes(),
        settings=settings,
        now=datetime(2026, 12, 2, 8),
    )
    review = review_schedule(storage.load_tasks(), schedule)

    assert schedule.events
    assert review.is_valid
    storage.save_schedule(schedule)
    assert storage.load_schedule() == schedule
    assert storage.load_tasks() == [task]
