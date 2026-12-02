from datetime import date, datetime, time
from html import escape
from uuid import uuid4

import streamlit as st

from components.task_card import render_task_card

from backend.models import Task, TaskStatus
from backend.service import (
    add_task,
    delete_task,
    get_tasks,
    update_task,
)


PRIORITY_COLORS = {
    "high": "#a78bfa",
    "medium": "#60a5fa",
    "low": "#36d399",
}


def _prepare_task_card(task: Task) -> dict:
    priority = (
        task.priority.value
        if task.priority is not None
        else None
    )

    if task.is_completed:
        priority_label = "Выполнено"
    elif priority is None:
        priority_label = "Не назначен"
    else:
        priority_label = {
            "high": "Высокий приоритет",
            "medium": "Средний приоритет",
            "low": "Низкий приоритет",
        }[priority]

    if task.daily_study_target_minutes is None:
        daily_load = "Дневная нагрузка не задана"
    else:
        hours, minutes = divmod(task.daily_study_target_minutes, 60)

        if hours and minutes:
            daily_load = f"{hours} ч. {minutes} мин. в день"
        elif hours:
            daily_load = f"{hours} ч. в день"
        else:
            daily_load = f"{minutes} мин. в день"

    return {
        "title": escape(task.title),
        "subject": escape(task.subject),
        "deadline": task.deadline.strftime("%d.%m.%Y"),
        "priority": priority_label,
        "duration": daily_load,
        "kind": "Учёба",
        "color": PRIORITY_COLORS.get(
            priority,
            "#a78bfa",
        ),
        "is_completed": task.is_completed,
    }


def _render_statistics(tasks: list[Task]) -> None:
    total = len(tasks)
    completed = sum(
        task.is_completed for task in tasks
    )
    active = total - completed

    metrics = [
        ("▣", total, "Всего заданий"),
        ("◷", active, "Активных"),
        ("✓", completed, "Выполнено"),
    ]

    columns = st.columns(3)

    for column, (icon, value, label) in zip(
        columns,
        metrics,
    ):
        with column:
            st.markdown(
                f"""
                <div class="metric">
                    <div class="metric-icon">{icon}</div>
                    <div>
                        <div class="metric-value">{value}</div>
                        <div class="metric-label">{label}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_add_task_form() -> None:
    with st.expander("＋ Добавить новое задание"):
        with st.form("task_form", clear_on_submit=True):
            title = st.text_input("Название задания")
            subject = st.text_input("Предмет")
            description = st.text_area("Описание задания")

            deadline = st.date_input(
                "Дедлайн",
                value=date.today(),
                min_value=date.today(),
            )

            submitted = st.form_submit_button(
                "Добавить задание",
                use_container_width=True,
            )

            if submitted:
                if not title.strip():
                    st.error("Укажи название задания.")

                elif not subject.strip():
                    st.error("Укажи предмет.")

                elif not description.strip():
                    st.error("Добавь описание задания.")

                else:
                    try:
                        task = Task(
                            id=uuid4().hex,
                            title=title.strip(),
                            subject=subject.strip(),
                            description=description.strip(),
                            deadline=datetime.combine(
                                deadline,
                                time(23, 59),
                            ),
                        )

                        add_task(task)

                        st.success("Задание добавлено!")
                        st.rerun()

                    except Exception as error:
                        st.error(
                            f"Не удалось добавить задание: {error}"
                        )


def _render_task_actions(task: Task) -> None:
    left, right = st.columns(2)

    with left:
        button_label = (
            "↩️"
            if task.is_completed
            else "✓"
        )

        button_help = (
            "Вернуть в работу"
            if task.is_completed
            else "Отметить выполненным"
        )

        if st.button(
            button_label,
            key=f"complete-{task.id}",
            help=button_help,
            use_container_width=True,
        ):
            try:
                updated_task = task.model_copy(
                    update={
                        "status": (
                            TaskStatus.NOT_STARTED
                            if task.is_completed
                            else TaskStatus.COMPLETED
                        )
                    }
                )

                update_task(updated_task)
                st.rerun()

            except Exception as error:
                st.error(
                    f"Не удалось обновить задание: {error}"
                )

    with right:
        if st.button(
            "🗑️",
            key=f"delete-{task.id}",
            help="Удалить задание",
            use_container_width=True,
        ):
            try:
                delete_task(task.id)
                st.rerun()

            except Exception as error:
                st.error(
                    f"Не удалось удалить задание: {error}"
                )


def render():
    st.markdown(
        '<div class="title">Мои задания</div>'
        '<p class="subtitle">'
        'Управляй учебными задачами и их приоритетами.'
        '</p>',
        unsafe_allow_html=True,
    )

    _render_add_task_form()

    try:
        tasks = get_tasks()

    except Exception as error:
        st.error(f"Не удалось загрузить задания: {error}")
        return

    _render_statistics(tasks)

    st.divider()

    st.markdown("### Список заданий")

    if not tasks:
        st.info(
            "Пока заданий нет. Добавь первое задание, "
            "чтобы начать планирование."
        )
        return

    filter_option = st.radio(
        "Фильтр заданий",
        options=[
            "Все",
            "Активные",
            "Выполненные",
        ],
        horizontal=True,
        label_visibility="collapsed",
    )

    if filter_option == "Активные":
        filtered_tasks = [
            task for task in tasks
            if not task.is_completed
        ]

    elif filter_option == "Выполненные":
        filtered_tasks = [
            task for task in tasks
            if task.is_completed
        ]

    else:
        filtered_tasks = tasks

    filtered_tasks = sorted(
        filtered_tasks,
        key=lambda task: (
            task.is_completed,
            task.deadline,
        ),
    )

    st.caption(
        f"Показано заданий: {len(filtered_tasks)}"
    )

    if not filtered_tasks:
        st.info("В этой категории пока нет заданий.")
        return

    for task in filtered_tasks:
        left, right = st.columns(
            [8, 1],
            vertical_alignment="center",
        )

        with left:
            render_task_card(
                _prepare_task_card(task)
            )

        with right:
            _render_task_actions(task)