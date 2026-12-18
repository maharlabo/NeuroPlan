from backend import graph
from backend.agents.intent import IntentType
from backend.models import Schedule


def test_operation_intents_route_to_extraction():
    for intent in (
        IntentType.ADD_TASK,
        IntentType.ADD_EVENT,
        IntentType.UPDATE_EVENT,
        IntentType.DELETE_EVENT,
        IntentType.UPDATE_SETTINGS,
    ):
        assert graph.route_intent({"intent": intent.value}) == "extract"


def test_confirmation_and_cancel_have_dedicated_routes():
    assert graph.route_intent({
        "intent": IntentType.CONFIRM_OPERATION.value,
    }) == "confirm"
    assert graph.route_intent({
        "intent": IntentType.CANCEL_OPERATION.value,
    }) == "cancel"


def test_general_chat_routes_to_conversation():
    assert graph.route_intent({
        "intent": IntentType.GENERAL_CHAT.value,
    }) == "conversation"


def test_conversation_node_passes_current_context(monkeypatch):
    captured = {}

    def fake_answer(**kwargs):
        captured.update(kwargs)
        return "Ответ помощника"

    monkeypatch.setattr(graph, "answer_assistant", fake_answer)
    result = graph.conversation_node({
        "message": "Привет",
        "schedule": Schedule(),
        "intent": IntentType.GENERAL_CHAT.value,
    })

    assert result["response"] == "Ответ помощника"
    assert captured["message"] == "Привет"
    assert (
        captured["additional_context"]["intent"]
        == IntentType.GENERAL_CHAT.value
    )
