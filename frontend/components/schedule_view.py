from datetime import date, datetime, time, timedelta
from html import escape
from pathlib import Path
from types import SimpleNamespace

import streamlit.components.v1 as components

_event_calendar_component = components.declare_component(
    "neuroplan_event_calendar",
    path=str(Path(__file__).parent / "event_calendar_component"),
)


def calendar_week_bounds(week_offset=0, today=None):
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    week_start = monday + timedelta(weeks=week_offset)
    return week_start, week_start + timedelta(days=6)


def sync_google_calendar_period(state, default_period, legacy_default=None):
    """Keep the picker aligned with the week until the user edits it."""
    selected_period = state.get("google_calendar_period")
    previous_default = state.get("_google_calendar_period_default")
    if (
        selected_period is None
        or selected_period == previous_default
        or (previous_default is None and selected_period == legacy_default)
    ):
        state["google_calendar_period"] = default_period
    state["_google_calendar_period_default"] = default_period


DAY_NAMES = [
    "Пн",
    "Вт",
    "Ср",
    "Чт",
    "Пт",
    "Сб",
    "Вс",
]

MONTH_NAMES = [
    "янв",
    "фев",
    "мар",
    "апр",
    "май",
    "июн",
    "июл",
    "авг",
    "сен",
    "окт",
    "ноя",
    "дек",
]

EVENT_COLORS = {
    "university": "#7655db",
    "study": "#278bb9",
    "personal": "#269b78",
    "other": "#77718f",
    "google": "#167b78",
    "recurring": "#7655db",
}

HOUR_HEIGHT = 64
DAY_HEIGHT = 24 * HOUR_HEIGHT

MIN_DAY_WIDTH = 150
MIN_EVENT_WIDTH = 150


def _local_datetime(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone().replace(tzinfo=None)

    return value


def _get_event_type(event):
    return (
        event.type.value if hasattr(event.type, "value") else str(event.type)
    )


def _get_max_lanes(events):
    if not events:
        return 1

    events = sorted(events, key=lambda item: item["start"])

    lane_ends = []
    max_lanes = 1

    for item in events:
        lane_index = None

        for index, lane_end in enumerate(lane_ends):
            if lane_end <= item["start"]:
                lane_index = index
                break

        if lane_index is None:
            lane_ends.append(item["end"])
        else:
            lane_ends[lane_index] = item["end"]

        max_lanes = max(max_lanes, len(lane_ends))

    return max_lanes


def _assign_lanes(events):
    """Распределяет пересекающиеся события по горизонтальным дорожкам."""
    events = sorted(events, key=lambda item: item["start"])

    groups = []
    current_group = []
    group_end = None

    for item in events:
        if current_group and item["start"] >= group_end:
            groups.append(current_group)
            current_group = []
            group_end = None

        current_group.append(item)

        if group_end is None or item["end"] > group_end:
            group_end = item["end"]

    if current_group:
        groups.append(current_group)

    for group in groups:
        lane_ends = []

        for item in group:
            lane_index = None

            for index, lane_end in enumerate(lane_ends):
                if lane_end <= item["start"]:
                    lane_index = index
                    break

            if lane_index is None:
                lane_index = len(lane_ends)
                lane_ends.append(item["end"])
            else:
                lane_ends[lane_index] = item["end"]

            item["lane"] = lane_index

        lane_count = len(lane_ends)

        for item in group:
            item["lane_count"] = lane_count


def _render_event(item, day_start):
    event = item["event"]

    start = item["start"]
    end = item["end"]

    visible_start = max(start, day_start)
    visible_end = min(end, day_start + timedelta(days=1))

    start_minutes = (visible_start - day_start).total_seconds() / 60

    duration_minutes = (visible_end - visible_start).total_seconds() / 60

    top = start_minutes / 60 * HOUR_HEIGHT
    height = duration_minutes / 60 * HOUR_HEIGHT

    lane_count = item["lane_count"]
    lane = item["lane"]

    width = 100 / lane_count
    left = lane * width

    event_type = item.get("event_type") or _get_event_type(event)

    color = EVENT_COLORS.get(
        event_type,
        EVENT_COLORS["other"],
    )

    title = escape(event.title)
    event_id = escape(str(event.id), quote=True)
    event_kind = item.get("event_kind", "event")
    is_google_event = event_kind == "google"
    selected = item.get("selected", False)
    selected_class = " selected" if selected else ""

    start_text = start.strftime("%H:%M")
    end_text = end.strftime("%H:%M")

    description = getattr(event, "description", None) or ""
    leader = getattr(event, "leader", None)

    tooltip_parts = [
        event.title,
        f"{start_text} – {end_text}",
    ]

    if description:
        tooltip_parts.append(description)

    if leader:
        tooltip_parts.append(f"Руководитель: {leader}")

    tooltip = escape("\n".join(tooltip_parts))

    details_html = ""

    if height >= 36:
        details = []

        if leader:
            details.append(f"Руководитель: {escape(leader)}")

        details.append(f"{start_text} – {end_text}")

        details_html = f"""
            <div class="week-event-time">
                {"<br>".join(details)}
            </div>
        """

    title_html = ""

    if height >= 20:
        title_html = f"""
            <div class="week-event-title">
                {title}
            </div>
        """

    if is_google_event:
        action_html = f"""
            <button class="week-event-action" type="button" hidden
                    data-action="hide" data-event-id="{event_id}"
                    data-event-kind="google"
                    title="Скрыть событие только в NeuroPlan">
                Скрыть из расписания
            </button>
        """
        source_badge = '<span class="week-google-badge">Google</span>'
        google_class = " google-calendar-event"
        event_style = f"background:{color};border:1px dashed #b7fff5;"
    else:
        action_label = (
            "Удалить занятие" if event_kind == "recurring" else "Удалить"
        )
        action_hint = (
            "Удалить постоянное занятие из всех недель"
            if event_kind == "recurring"
            else "Удалить выбранный блок"
        )
        action_html = f"""
            <button class="week-event-action" type="button" hidden
                    data-action="delete" data-event-id="{event_id}"
                    data-event-kind="{event_kind}"
                    title="{action_hint}">{action_label}</button>
        """
        source_badge = ""
        google_class = ""
        event_style = f"background:{color};"

    return f"""
        <div class="week-event-wrap{selected_class}{google_class}"
             style="
                top:{top:.2f}px;
                height:{height:.2f}px;
                left:calc({left:.4f}% + 2px);
                width:calc({width:.4f}% - 4px);
             ">
            <div class="week-event-link" role="button" tabindex="0"
               data-action="select" data-event-id="{event_id}"
               data-event-kind="{event_kind}"
               aria-label="Выбрать событие: {tooltip}"
               title="Нажми, чтобы выбрать событие"
               style="{event_style}">
                <span class="week-event-content">
                    {source_badge}
                    {title_html}
                    {details_html}
                </span>
            </div>
            {action_html}
        </div>
    """


def _google_display_event(event):
    """Convert an MCP event dictionary to the calendar's object interface."""
    if not isinstance(event, dict):
        return event
    return SimpleNamespace(
        id=event.get("id"),
        title=event.get("title") or "(Без названия)",
        description=event.get("description"),
        start=event.get("start"),
        end=event.get("end"),
        type="google",
    )


def _prepare_events(events, recurring_classes, days, google_events=None):
    prepared_events = []

    for event in events:
        start = _local_datetime(event.start)
        end = _local_datetime(event.end)

        if end <= start:
            continue

        prepared_events.append(
            {
                "event": event,
                "start": start,
                "end": end,
                "event_kind": "event",
            }
        )

    seen_google_ids = set()
    for raw_event in google_events or []:
        event = _google_display_event(raw_event)
        if not event.id or event.id in seen_google_ids:
            continue
        seen_google_ids.add(event.id)
        start = _local_datetime(event.start)
        end = _local_datetime(event.end)
        if end <= start:
            continue
        prepared_events.append(
            {
                "event": event,
                "start": start,
                "end": end,
                "event_type": "google",
                "event_kind": "google",
            }
        )

    for day in days:
        for class_item in recurring_classes:
            if class_item.day_of_week != day.weekday():
                continue

            start_time = time.fromisoformat(class_item.start_time)
            end_time = time.fromisoformat(class_item.end_time)

            start = datetime.combine(day, start_time)
            end = datetime.combine(day, end_time)

            prepared_events.append(
                {
                    "event": class_item,
                    "start": start,
                    "end": end,
                    "event_type": "recurring",
                    "event_kind": "recurring",
                }
            )

    return prepared_events


def render_week_view(
    events,
    week_start: date,
    recurring_classes=None,
    google_events=None,
    selected_event_id: str | None = None,
    selected_event_type: str = "event",
):
    if recurring_classes is None:
        recurring_classes = []

    days = [week_start + timedelta(days=offset) for offset in range(7)]

    prepared_events = _prepare_events(
        events,
        recurring_classes,
        days,
        google_events,
    )

    day_widths = []

    for day in days:
        day_start = datetime.combine(day, time.min)
        day_end = day_start + timedelta(days=1)

        day_events = [
            item
            for item in prepared_events
            if item["start"] < day_end and item["end"] > day_start
        ]

        max_lanes = _get_max_lanes(day_events)

        day_widths.append(
            max(
                MIN_DAY_WIDTH,
                max_lanes * MIN_EVENT_WIDTH,
            )
        )

    columns = " ".join(f"{width}px" for width in day_widths)

    calendar_width = 62 + sum(day_widths)

    header = """
    <div class="week-calendar">
        <div class="week-header">
            <div class="week-time-header"></div>
    """

    for day in days:
        is_today = day == date.today()

        header += f"""
            <div class="week-day-header {"today" if is_today else ""}">
                <div class="week-day-name">
                    {DAY_NAMES[day.weekday()]}
                </div>

                <div class="week-day-number">
                    {day.day}
                </div>

                <div class="week-month">
                    {MONTH_NAMES[day.month - 1]}
                </div>
            </div>
        """

    header += """
        </div>

        <div class="week-body">
            <div class="week-time-column">
    """

    for hour in range(24):
        header += f"""
            <div class="week-time-label">
                {hour:02d}:00
            </div>
        """

    header += """
            </div>

            <div class="week-days">
    """

    for day in days:
        day_start = datetime.combine(day, time.min)
        day_end = day_start + timedelta(days=1)

        is_today = day == date.today()

        day_events = [
            item.copy()
            for item in prepared_events
            if item["start"] < day_end and item["end"] > day_start
        ]

        for item in day_events:
            item["selected"] = (
                str(item["event"].id) == str(selected_event_id)
                and item.get("event_kind", "event") == selected_event_type
            )

        _assign_lanes(day_events)

        event_html = ""

        for item in day_events:
            event_html += _render_event(item, day_start)

        header += f"""
            <div class="week-day-column {"today-column" if is_today else ""}">
                <div class="week-day-dismiss"
                     aria-label="Закрыть выбор события"></div>
                {event_html}
            </div>
        """

    header += """
            </div>
        </div>
    </div>
    """

    styles = f"""
    <style>
        .week-calendar {{
            width: max(100%, {calendar_width}px);
            overflow: visible;
            border: 1px solid #302b54;
            border-radius: 15px;
            background: #19172f;
        }}

        .week-header {{
            display: grid;
            grid-template-columns: 62px {columns};
            width: {calendar_width}px;
            position: sticky;
            top: 0;
            z-index: 20;
            background: #201d3d;
            border-bottom: 1px solid #393354;
        }}

        .week-time-header {{
            border-right: 1px solid #393354;
        }}

        .week-day-header {{
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            gap: 3px;
            padding: 12px 4px;
            box-sizing: border-box;
            border-left: 1px solid #393354;
        }}

        .week-day-header.today {{
            background: #30245a;
        }}

        .week-day-name {{
            color: #aaa5ca;
            font-size: 12px;
            font-weight: 600;
        }}

        .week-day-number {{
            color: #fff;
            font-size: 23px;
            font-weight: 800;
        }}

        .week-month {{
            color: #aaa5ca;
            font-size: 11px;
        }}

        .week-body {{
            position: relative;
            display: grid;
            grid-template-columns: 62px {columns};
            width: {calendar_width}px;
        }}

        .week-day-dismiss {{
            position: absolute;
            inset: 0;
            z-index: 1;
            cursor: default;
        }}

        .week-time-column,
        .week-days {{
            position: relative;
            z-index: 2;
        }}

        .week-time-column {{
            height: {DAY_HEIGHT}px;
            background: #19172f;
        }}

        .week-time-label {{
            height: {HOUR_HEIGHT}px;
            box-sizing: border-box;
            padding: 5px 7px 0 0;
            text-align: right;
            color: #aaa5ca;
            font-size: 11px;
            font-variant-numeric: tabular-nums;
            border-bottom: 1px solid #302b54;
        }}

        .week-days {{
            display: grid;
            grid-template-columns: {columns};
            width: {sum(day_widths)}px;
        }}

        .week-day-column {{
            position: relative;
            height: {DAY_HEIGHT}px;
            min-width: 0;
            box-sizing: border-box;
            border-left: 1px solid #393354;
            background:
                repeating-linear-gradient(
                    to bottom,
                    transparent 0px,
                    transparent {HOUR_HEIGHT - 1}px,
                    #302b54 {HOUR_HEIGHT - 1}px,
                    #302b54 {HOUR_HEIGHT}px
                );
        }}

        .week-day-column.today-column {{
            background-color: rgba(112, 64, 223, 0.06);
        }}

        .week-event-wrap {{
            position: absolute;
            z-index: 3;
        }}

        .week-event-wrap.selected {{
            z-index: 15;
        }}

        .week-event-link {{
            position: relative;
            display: block;
            width: 100%;
            height: 100%;
            box-sizing: border-box;
            overflow: hidden;
            padding: 5px 6px;
            border-radius: 7px;
            border-left: 3px solid rgba(255,255,255,.55);
            box-shadow: 0 3px 9px rgba(0,0,0,.2);
            color: white;
            text-decoration: none;
            cursor: pointer;
            transition: filter .12s ease;
            border: 0;
            text-align: left;
        }}

        .week-event-link:hover {{
            filter: brightness(1.15);
            text-decoration: none;
        }}

        .week-event-link:focus-visible {{
            outline: 2px solid #ffffff;
            outline-offset: 1px;
        }}

        .week-event-action[hidden] {{
            display: none !important;
        }}

        .week-event-action {{
            position: absolute;
            top: calc(100% + 5px);
            left: 0;
            z-index: 30;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 88px;
            padding: 8px 12px;
            border: 1px solid #55477f;
            border-radius: 8px;
            cursor: pointer;
            background: #211b3d;
            box-shadow: 0 5px 18px rgba(0,0,0,.38);
            color: #ffffff !important;
            font-size: 12px;
            font-weight: 700;
            text-decoration: none !important;
            white-space: nowrap;
        }}

        .week-event-wrap.action-above .week-event-action {{
            top: auto;
            bottom: calc(100% + 5px);
        }}

        .week-event-action:hover {{
            background: #38285f;
            border-color: #8c70d7;
        }}

        .week-event-title {{
            font-size: 11px;
            line-height: 1.3;
            font-weight: 800;
            overflow-wrap: anywhere;
        }}

        .week-google-badge {{
            display: inline-block;
            margin-right: 4px;
            padding: 1px 4px;
            border-radius: 4px;
            background: rgba(0, 0, 0, .24);
            color: #d3fffa;
            font-size: 8px;
            font-weight: 800;
            vertical-align: 1px;
        }}

        .week-event-time {{
            margin-top: 4px;
            font-size: 9px;
            line-height: 1.2;
            opacity: .9;
            font-variant-numeric: tabular-nums;
        }}

        @media (max-width: 700px) {{
            .week-calendar {{
                border-radius: 10px;
            }}
        }}
    </style>
    """

    result = _event_calendar_component(
        html=styles + header,
        key="neuroplan_event_calendar",
        default=None,
    )
    return result
