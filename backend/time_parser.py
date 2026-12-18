import re


def extract_task_daily_minutes_from_answer(message: str) -> int | None:
    """Parse a direct answer to the per-task daily-time question.

    Supports answers such as "2 часа", "2 часа и 30 минут",
    "1,5 часа", "60 минут", "полчаса" and "полтора часа".
    """
    text = message.casefold().strip().replace(",", ".")

    if not text:
        return None

    negative_duration = (
        r"(?:[-−]\s*|\bминус\s+)"
        r"(?:\d+(?:\.\d+)?\s*(?:час(?:а|ов)?|ч\b|минут(?:а|ы)?|мин\b)"
        r"|полчаса\b|полтор(?:а|ы)\s+час)"
    )
    if re.search(negative_duration, text):
        return None

    if re.search(r"\bполчаса\b", text):
        hour_minutes = 30
    elif re.search(r"\bполтор(?:а|ы)\s+час", text):
        hour_minutes = 90
    else:
        hours_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:час(?:а|ов)?|ч\b)",
            text,
        )
        hour_minutes = (
            round(float(hours_match.group(1)) * 60) if hours_match else 0
        )

    minutes_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:минут(?:а|ы)?|мин\b)",
        text,
    )

    total_minutes = hour_minutes
    if minutes_match:
        total_minutes += round(float(minutes_match.group(1)))

    if 0 < total_minutes <= 1440:
        return total_minutes

    return None
