from backend.skill_loader import load_neuroplan_skill


def test_neuroplan_skill_is_loaded_without_frontmatter():
    skill = load_neuroplan_skill()

    assert skill.startswith("# Skill: ИИ-помощник NeuroPlan")
    assert "Сценарий подготовки к экзамену или контрольной" in skill
    assert not skill.startswith("---")
