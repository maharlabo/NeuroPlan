from functools import lru_cache
from pathlib import Path

SKILL_PATH = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "neuroplan-student-assistant"
    / "SKILL.md"
)


@lru_cache(maxsize=1)
def load_neuroplan_skill() -> str:
    """Load the NeuroPlan assistant skill for inclusion in LLM prompts."""
    if not SKILL_PATH.is_file():
        raise FileNotFoundError(
            f"NeuroPlan skill file was not found: {SKILL_PATH}"
        )

    content = SKILL_PATH.read_text(encoding="utf-8").strip()

    if content.startswith("---"):
        _, separator, body = content[3:].partition("---")
        if separator:
            content = body.strip()

    if not content:
        raise ValueError("NeuroPlan skill file is empty")

    return content
