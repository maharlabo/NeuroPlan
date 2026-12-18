from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import graph, skill_loader
from backend.agents import assistant
from backend.agents.intent import IntentResult, IntentType


@pytest.fixture
def skill_path(tmp_path, monkeypatch):
    path = tmp_path / "SKILL.md"
    path.write_text(
        "---\nname: test\n---\n# Правила диалога", encoding="utf-8"
    )
    monkeypatch.setattr(skill_loader, "SKILL_PATH", path)
    skill_loader.load_neuroplan_skill.cache_clear()
    yield path
    skill_loader.load_neuroplan_skill.cache_clear()


def test_skill_is_sent_once_to_model_in_main_dialogue(skill_path, monkeypatch):
    captured = []
    reads = []
    read_text = Path.read_text

    def tracked_read(path, *args, **kwargs):
        if path == skill_path:
            reads.append(path)
        return read_text(path, *args, **kwargs)

    class Model:
        def invoke(self, messages):
            captured.append(messages)
            return SimpleNamespace(content="Обычный ответ")

    monkeypatch.setattr(Path, "read_text", tracked_read)
    monkeypatch.setattr(assistant, "ChatOllama", lambda **_: Model())
    monkeypatch.setattr(
        graph,
        "detect_intent",
        lambda **_: IntentResult(
            intent=IntentType.GENERAL_CHAT, explanation=""
        ),
    )

    for _ in range(2):
        result = graph.run_assistant("Привет")
        assert result["response"] == "Обычный ответ"

    assert reads == [skill_path]
    for messages in captured:
        assert [m for m in messages if m[0] == "system"] == [
            ("system", "# Правила диалога")
        ]
        assert "Правила диалога" not in messages[-1][1]
        assert "Всегда отвечай на русском языке" in messages[-1][1]


@pytest.mark.parametrize("failure", ["missing", "unreadable", "empty"])
def test_dialogue_continues_without_skill(skill_path, monkeypatch, failure):
    if failure == "missing":
        skill_path.unlink()
    elif failure == "empty":
        skill_path.write_text("", encoding="utf-8")
    else:

        def fail_read(*_args, **_kwargs):
            raise OSError("read failed")

        monkeypatch.setattr(Path, "read_text", fail_read)

    class Model:
        def invoke(self, messages):
            assert len(messages) == 1
            assert messages[0][0] == "human"
            return SimpleNamespace(content="Привет!")

    monkeypatch.setattr(assistant, "ChatOllama", lambda **_: Model())
    monkeypatch.setattr(
        graph,
        "detect_intent",
        lambda **_: IntentResult(
            intent=IntentType.GENERAL_CHAT, explanation=""
        ),
    )
    assert graph.run_assistant("Привет")["response"] == "Привет!"
