from datetime import datetime

from backend.agents.reviewer import review_schedule
from backend.agents.scheduler import generate_schedule
from backend.models import (
    CalendarEvent,
    EventType,
    Schedule,
    Task,
    UserSettings,
)


def make_task(task_id="task-1", deadline=datetime(2026, 12, 5, 18)):
    return Task(
        id=task_id, title="Лабораторная работа", subject="Python",
        deadline=deadline, daily_study_target_minutes=60,
    )


def make_event(event_id, task_id, start, end):
    return CalendarEvent(
        id=event_id, task_id=task_id, title=f"Учебный блок {event_id}",
        start=start, end=end, type=EventType.STUDY,
    )


def test_review_accepts_nonconflicting_schedule():
    task = make_task()
    schedule = Schedule(
        events=[
            make_event(
                "e1", task.id, datetime(2026, 12, 1, 9),
                datetime(2026, 12, 1, 10),
            ),
            make_event(
                "e2", task.id, datetime(2026, 12, 1, 10, 15),
                datetime(2026, 12, 1, 11),
            ),
        ]
    )
    result = review_schedule([task], schedule)
    assert result.is_valid
    assert result.issues == []
    assert isinstance(result.summary, str)


def test_scheduler_reports_unallocated_target_when_time_is_short():
    task = make_task(deadline=datetime(2026, 12, 3, 18))
    settings = UserSettings(
        daily_study_minutes=60,
        daily_start_time="09:00",
        daily_end_time="09:30",
        daily_commute_minutes=0,
        daily_rest_minutes=0,
    )
    schedule = generate_schedule(
        [task], [], settings, now=datetime(2026, 12, 2, 8),
    )
    assert schedule.unallocated_minutes == 30
    assert schedule.is_feasible is False


def test_review_reports_overlapping_proposed_events():
    task = make_task()
    schedule = Schedule(
        events=[
            make_event(
                "e1", task.id, datetime(2026, 12, 1, 9),
                datetime(2026, 12, 1, 12),
            ),
            make_event(
                "e2", task.id, datetime(2026, 12, 1, 10),
                datetime(2026, 12, 1, 10, 30),
            ),
            make_event(
                "e3", task.id, datetime(2026, 12, 1, 11),
                datetime(2026, 12, 1, 11, 30),
            ),
        ]
    )
    result = review_schedule([task], schedule)
    overlaps = [
        issue for issue in result.issues if "пересекаются" in issue
    ]
    assert len(overlaps) == 2


def test_review_reports_event_after_deadline():
    task = make_task(deadline=datetime(2026, 12, 1, 10))
    result = review_schedule(
        [task],
        Schedule(
            events=[
                make_event(
                    "late", task.id, datetime(2026, 12, 1, 9),
                    datetime(2026, 12, 1, 10, 30),
                ),
            ]
        ),
    )
    assert not result.is_valid
    assert any("за срок сдачи" in issue for issue in result.issues)


def test_review_reports_unknown_task_reference():
    event = make_event(
        "orphan", "missing-task", datetime(2026, 12, 1, 9),
        datetime(2026, 12, 1, 10),
    )
    result = review_schedule([], Schedule(events=[event]))
    assert any("несуществующим заданием" in issue for issue in result.issues)
