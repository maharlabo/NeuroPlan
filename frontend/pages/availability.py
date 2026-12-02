from datetime import time

import streamlit as st

from backend.models import Availability
from backend.service import (
    get_availability,
    update_availability,
)

DAYS = [
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
]


def render():
    st.markdown(
        '<div class="title">Моя доступность</div>'
        '<p class="subtitle">'
        'Укажи свободное время, чтобы NeuroPlan '
        'не назначал задания на часы занятий.'
        '</p>',
        unsafe_allow_html=True,
    )

    try:
        current_availability = get_availability()

    except Exception as error:
        st.error(
            f"Не удалось загрузить доступность: {error}"
        )
        return

    availability_by_day = {}

    for item in current_availability:
        availability_by_day.setdefault(
            item.day_of_week,
            [],
        ).append(item)

    with st.form("availability_form"):
        st.markdown("### Свободное время по дням недели")

        new_availability = []
        validation_errors = []

        for day_index, day_name in enumerate(DAYS):
            saved_intervals = availability_by_day.get(
                day_index,
                [],
            )

            saved_interval = (
                saved_intervals[0]
                if saved_intervals
                else None
            )

            default_start = (
                time.fromisoformat(saved_interval.start_time)
                if saved_interval
                else time(9, 0)
            )

            default_end = (
                time.fromisoformat(saved_interval.end_time)
                if saved_interval
                else time(17, 0)
            )

            st.markdown(f"**{day_name}**")

            enabled = st.checkbox(
                "Свободен в этот день",
                value=saved_interval is not None,
                key=f"availability-enabled-{day_index}",
            )

            start_col, end_col = st.columns(2)

            with start_col:
                start_time = st.time_input(
                    "Начало",
                    value=default_start,
                    key=f"availability-start-{day_index}",
                    disabled=not enabled,
                    step=900,
                )

            with end_col:
                end_time = st.time_input(
                    "Конец",
                    value=default_end,
                    key=f"availability-end-{day_index}",
                    disabled=not enabled,
                    step=900,
                )

            if enabled:
                if end_time <= start_time:
                    validation_errors.append(
                        f"{day_name}: время окончания "
                        "должно быть позже начала."
                    )
                else:
                    new_availability.append(
                        Availability(
                            day_of_week=day_index,
                            start_time=start_time.strftime("%H:%M"),
                            end_time=end_time.strftime("%H:%M"),
                        )
                    )

            st.divider()

        submitted = st.form_submit_button(
            "Сохранить доступность",
            use_container_width=True,
        )

        if submitted:
            if validation_errors:
                for error in validation_errors:
                    st.error(error)
            else:
                try:
                    update_availability(new_availability)

                    st.success(
                        "Доступность успешно сохранена!"
                    )

                    st.rerun()

                except Exception as error:
                    st.error(
                        f"Не удалось сохранить доступность: {error}"
                    )

    st.caption(
        "Сохранённые интервалы будут учитываться "
        "при автоматическом построении расписания."
    )