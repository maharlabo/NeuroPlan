import pytest

from backend.time_parser import extract_task_daily_minutes_from_answer


def test_five_hours_is_parsed_as_300_minutes():
    assert extract_task_daily_minutes_from_answer("5 часов") == 300


def test_daily_time_variants_are_parsed():
    assert (
        extract_task_daily_minutes_from_answer("примерно 2 часа в день")
        == 120
    )
    assert extract_task_daily_minutes_from_answer("90 минут") == 90
    assert extract_task_daily_minutes_from_answer("полтора часа") == 90


def test_non_duration_answer_is_not_guessed():
    assert extract_task_daily_minutes_from_answer("не знаю") is None


def test_task_daily_time_parser_accepts_hours_and_minutes_together():
    assert (
        extract_task_daily_minutes_from_answer("2 часа и 0 минут")
        == 120
    )
    assert extract_task_daily_minutes_from_answer("1,5 часа") == 90
    assert extract_task_daily_minutes_from_answer("60 минут") == 60


@pytest.mark.parametrize(
    ("answer", "minutes"),
    [
        ("полчаса и 15 минут", 45),
        ("полтора часа и 15 минут", 105),
        ("2 часа и 30 минут", 150),
    ],
)
def test_compound_durations_include_minutes(answer, minutes):
    assert extract_task_daily_minutes_from_answer(answer) == minutes


@pytest.mark.parametrize(
    "answer",
    [
        "-2 часа",
        "- 30 минут",
        "−0,5 часа",
        "минус 2 часа",
        "минус полчаса",
        "2 часа и -15 минут",
        "−полтора часа",
    ],
)
def test_negative_durations_are_rejected(answer):
    assert extract_task_daily_minutes_from_answer(answer) is None
