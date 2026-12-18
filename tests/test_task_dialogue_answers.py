from datetime import datetime

from backend import graph
from backend.agents.extractor import ExtractionResult
from backend.agents.intent import IntentType


def test_task_title_answer_is_saved_without_llm_guess(monkeypatch):
    monkeypatch.setattr(
        graph,
        "extract_details",
        lambda **kwargs: ExtractionResult(task_subject="Python"),
    )

    result = graph.extract_node({
        "message": "Python",
        "intent": IntentType.ADD_TASK.value,
        "now": datetime(2026, 12, 18, 12, 0),
        "conversation_history": [
            {
                "role": "assistant",
                "content": "Как называется задание?",
            },
        ],
        "draft_intent": {
            "intent": IntentType.ADD_TASK.value,
            "data": {},
            "awaiting_field": "task_title",
        },
    })

    assert result["extracted_data"]["task_title"] == "Python"
    assert result["extracted_data"]["task_subject"] == "Python"


def test_task_daily_time_answer_is_parsed_deterministically(monkeypatch):
    monkeypatch.setattr(
        graph,
        "extract_details",
        lambda **kwargs: ExtractionResult(),
    )

    result = graph.extract_node({
        "message": "2 часа и 0 минут",
        "intent": IntentType.ADD_TASK.value,
        "now": datetime(2026, 12, 18, 12, 0),
        "conversation_history": [
            {
                "role": "assistant",
                "content": (
                    "Сколько времени в день готов уделять "
                    "именно этой задаче?"
                ),
            },
        ],
        "draft_intent": {
            "intent": IntentType.ADD_TASK.value,
            "data": {
                "task_title": "Python",
                "task_subject": "Python",
            },
            "awaiting_field": "task_daily_study_minutes",
        },
    })

    assert result["extracted_data"]["task_daily_study_minutes"] == 120
    assert (
        result["extracted_data"]["task_daily_study_time_unknown"]
        is False
    )


def test_short_task_answer_keeps_add_task_intent():
    result = graph.detect_intent_node({
        "message": "60 минут",
        "conversation_history": [],
        "draft_intent": {
            "intent": IntentType.ADD_TASK.value,
            "data": {},
            "awaiting_field": "task_daily_study_minutes",
        },
    })

    assert result["intent"] == IntentType.ADD_TASK.value
    assert result["mode"] == "work"
