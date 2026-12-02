from datetime import date, datetime, timedelta
from html import escape

import streamlit as st

from backend.service import (
    get_schedule,
    get_tasks,
)


def _local_date(value: datetime) -> date:
    if value.tzinfo is not None:
        return value.astimezone().date()

    return value.date()


def _metric(icon: str, value: str, label: str) -> str:
    return (
        '<div class="metric">'
        f'<div class="metric-icon">{icon}</div>'
        '<div>'
        f'<div class="metric-value">{value}</div>'
        f'<div class="metric-label">{label}</div>'
        '</div>'
        '</div>'
    )


def _schedule_markup(events) -> str:
    if not events:
        return (
            '<div class="item-sub">'
            'На сегодня пока ничего не запланировано.'
            '</div>'
        )

    rows = []

    for event in events:
        start = event.start.strftime("%H:%M")
        end = event.end.strftime("%H:%M")
        title = escape(event.title)

        duration = int(
            (event.end - event.start).total_seconds() // 60
        )

        rows.append(
            f"""
            <div class="timeline-row">
                <div class="timeline-time">
                    {start} – {end}
                </div>
                <div class="dot" style="--dot:#7c3aed"></div>
                <div>
                    <div class="item-title">{title}</div>
                    <div class="item-sub">
                        Запланировано • {duration} мин
                    </div>
                </div>
                <span class="pill" style="background:#7c3aed">
                    Учёба
                </span>
            </div>
            """
        )

    return "".join(rows)


def _weekly_bars(events, today: date) -> str:
    monday = today - timedelta(days=today.weekday())

    daily_minutes = [0] * 7

    for event in events:
        event_day = _local_date(event.start)
        difference = (event_day - monday).days

        if 0 <= difference < 7:
            duration = int(
                (event.end - event.start).total_seconds() // 60
            )

            daily_minutes[difference] += duration

    maximum = max(daily_minutes, default=0)

    if maximum == 0:
        maximum = 1

    bars = []

    for index, minutes in enumerate(daily_minutes):
        height = max(4, int(minutes / maximum * 70))
        hours = minutes / 60

        bars.append(
            f"""
            <div class="weekly-day">
                <div class="bar" style="height:{height}px"></div>
                <div class="bar-label">
                    {["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"][index]}
                </div>
                <div class="bar-label">
                    {hours:.1f} ч
                </div>
            </div>
            """
        )

    return "".join(bars)


def render():
    today = date.today()

    st.markdown(
        '<div class="title">Добрый день! 👋</div>'
        '<p class="subtitle">'
        'Вот что запланировано на сегодня.'
        '</p>',
        unsafe_allow_html=True,
    )

    try:
        tasks = get_tasks()
        schedule = get_schedule()

    except Exception as error:
        st.error(f"Не удалось загрузить данные: {error}")
        return

    today_events = [
        event
        for event in schedule.events
        if _local_date(event.start) == today
    ]

    today_events.sort(key=lambda event: event.start)

    today_minutes = sum(
        int(
            (event.end - event.start).total_seconds() // 60
        )
        for event in today_events
    )

    metrics = (
        _metric(
            "▰",
            str(len(tasks)),
            "Заданий<br>всего",
        )
        +
        _metric(
            "▣",
            str(len(schedule.events)),
            "Событий<br>в календаре",
        )
        +
        _metric(
            "◷",
            f"{today_minutes / 60:.1f} ч",
            "Плановая<br>нагрузка сегодня",
        )
    )

    upcoming_tasks = sorted(
        [
            task
            for task in tasks
            if task.deadline.date() >= today
        ],
        key=lambda task: task.deadline,
    )[:3]

    deadlines = "".join(
        f"""
        <div class="deadline" style="--deadline:#7c3aed">
            <b>{escape(task.title)}</b>
            <span>{task.deadline.strftime("%d.%m.%Y")}</span>
        </div>
        """
        for task in upcoming_tasks
    )

    if not deadlines:
        deadlines = (
            '<div class="item-sub">'
            'Ближайших дедлайнов нет.'
            '</div>'
        )

    bars = _weekly_bars(schedule.events, today)

    if not tasks:
        recommendation = (
            "Добавь первое задание, чтобы NeuroPlan "
            "смог помочь с планированием."
        )
    elif not schedule.events:
        recommendation = (
            "Расскажи ИИ-помощнику о своих занятиях, "
            "чтобы начать планирование."
        )
    elif today_minutes >= 240:
        recommendation = (
            "Сегодня запланировано больше четырёх часов работы. "
            "Не забывай делать перерывы."
        )
    else:
        recommendation = (
            "План на сегодня готов. Выполняй задания "
            "последовательно и не забывай отдыхать."
        )

    schedule_markup = _schedule_markup(today_events)

    st.html(
        f"""
        <div class="dashboard-grid">
            <section>
                <div class="metrics-grid">
                    {metrics}
                </div>

                <div class="panel plan-panel">
                    <div class="panel-title">
                        ▣ &nbsp; План на сегодня
                        <span class="ai-badge">
                            AI оптимизировано ✨
                        </span>
                    </div>

                    {schedule_markup}
                </div>

                <div class="bottom-grid">
                    <div class="panel">
                        <div class="panel-title">
                            Нагрузка на неделю
                        </div>
                        <div class="weekly">
                            {bars}
                        </div>
                    </div>

                    <div class="panel">
                        <div class="panel-title">
                            💡 &nbsp; Рекомендации от NeuroPlan
                        </div>
                        <div class="tip">
                            {escape(recommendation)}
                        </div>
                    </div>
                </div>
            </section>

            <aside>
                <div class="bot-card">
                    <div class="bot">
                        <div class="bot-cap"></div>
                        <div class="bot-head"></div>
                        <div class="bot-screen"></div>
                        <i class="eye one"></i>
                        <i class="eye two"></i>
                        <div class="bot-body"></div>
                    </div>

                    <div class="bot-note">
                        NeuroPlan готов помочь!
                        <br>
                        <b>Учись умнее 💜</b>
                    </div>
                </div>

                <div class="panel deadlines-panel">
                    <div class="panel-title">
                        🔔 &nbsp; Ближайшие дедлайны
                    </div>
                    {deadlines}
                </div>
            </aside>
        </div>
        """
    )