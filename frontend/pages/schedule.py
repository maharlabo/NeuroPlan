from datetime import date, datetime, time, timedelta
from uuid import uuid4

import streamlit as st
from components.schedule_view import (
    calendar_week_bounds,
    render_week_view,
    sync_google_calendar_period,
)

from backend.google_calendar import (
    GoogleCalendarClient,
    GoogleCalendarError,
)
from backend.google_calendar_preferences import (
    hide_google_event,
    load_hidden_google_event_ids,
    partition_google_events,
    restore_google_event,
    visible_google_events,
)
from backend.models import RecurringClass, UserSettings
from backend.service import (
    add_recurring_class,
    delete_event,
    delete_recurring_class,
    get_recurring_classes,
    get_schedule,
    get_settings,
    update_recurring_class,
    update_settings,
)

DAYS_OF_WEEK = [
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
]


def _render_personal_time_settings():
    st.markdown("### Моё личное время")
    st.caption(
        "Укажи, в какие часы ты готов заниматься, сколько времени "
        "закладывать на дорогу до университета и на отдых после пар."
    )

    try:
        current_settings = get_settings() or UserSettings()
    except Exception as error:
        st.error(f"Не удалось загрузить личные настройки времени: {error}")
        return

    default_start = time.fromisoformat(
        current_settings.daily_start_time or "08:00"
    )
    default_end = time.fromisoformat(
        current_settings.daily_end_time or "23:00"
    )

    with st.form("personal_time_settings_form"):
        start_col, end_col = st.columns(2)

        with start_col:
            daily_start = st.time_input(
                "Готов начинать занятия с",
                value=default_start,
                step=900,
            )

        with end_col:
            daily_end = st.time_input(
                "Готов заниматься до",
                value=default_end,
                step=900,
            )

        commute_col, rest_col = st.columns(2)

        with commute_col:
            commute_minutes = st.number_input(
                "Время на дорогу до университета (мин.)",
                min_value=0,
                max_value=360,
                step=15,
                value=current_settings.daily_commute_minutes,
            )

        with rest_col:
            rest_minutes = st.number_input(
                "Отдых после университета (мин.)",
                min_value=0,
                max_value=360,
                step=15,
                value=current_settings.daily_rest_minutes,
            )

        submitted = st.form_submit_button(
            "Сохранить личное время",
            use_container_width=True,
        )

    if submitted:
        if daily_end <= daily_start:
            st.error("Время окончания должно быть позже времени начала.")
            return

        try:
            updated_settings = current_settings.model_copy(
                update={
                    "daily_start_time": daily_start.strftime("%H:%M"),
                    "daily_end_time": daily_end.strftime("%H:%M"),
                    "daily_commute_minutes": int(commute_minutes),
                    "daily_rest_minutes": int(rest_minutes),
                }
            )
            update_settings(updated_settings)
            st.success("Личное время сохранено.")
            st.rerun()
        except Exception as error:
            st.error(f"Не удалось сохранить личное время: {error}")


def _render_statistics(events):
    total_blocks = len(events)

    total_minutes = sum(
        int((event.end - event.start).total_seconds() // 60)
        for event in events
    )

    total_hours = total_minutes / 60

    columns = st.columns(2)

    with columns[0]:
        st.markdown(
            f"""
            <div class="metric">
                <div class="metric-icon">▣</div>
                <div>
                    <div class="metric-value">{total_blocks}</div>
                    <div class="metric-label">Запланировано блоков</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with columns[1]:
        st.markdown(
            f"""
            <div class="metric">
                <div class="metric-icon">◷</div>
                <div>
                    <div class="metric-value">{total_hours:.1f} ч</div>
                    <div class="metric-label">Общая нагрузка</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_add_recurring_class():
    with st.expander("Добавить постоянное занятие"):
        with st.form("add_recurring_class_form"):
            title = st.text_input("Название предмета")

            day_of_week = st.selectbox(
                "День недели",
                options=range(7),
                format_func=lambda day: DAYS_OF_WEEK[day],
            )

            columns = st.columns(2)

            with columns[0]:
                start_time = st.time_input(
                    "Время начала",
                    value=time(9, 0),
                )

            with columns[1]:
                end_time = st.time_input(
                    "Время окончания",
                    value=time(10, 30),
                )

            location = st.text_input(
                "Аудитория",
                placeholder="Например, 305",
            )

            leader = st.text_input(
                "Руководитель",
                placeholder="ФИО преподавателя",
            )

            submitted = st.form_submit_button(
                "Добавить занятие",
                use_container_width=True,
            )

            if submitted:
                try:
                    if not title.strip():
                        raise ValueError("Укажи название предмета.")

                    class_item = RecurringClass(
                        id=str(uuid4()),
                        title=title.strip(),
                        day_of_week=day_of_week,
                        start_time=start_time.strftime("%H:%M"),
                        end_time=end_time.strftime("%H:%M"),
                        location=location.strip() or None,
                        leader=leader.strip() or None,
                    )

                    add_recurring_class(class_item)

                    st.success("Занятие добавлено в постоянное расписание.")
                    st.rerun()

                except Exception as error:
                    st.error(f"Не удалось добавить занятие: {error}")


def _render_manage_recurring_classes(classes):
    if not classes:
        return

    with st.expander("Управление постоянными занятиями"):
        for class_item in sorted(
            classes,
            key=lambda item: (
                item.day_of_week,
                item.start_time,
            ),
        ):
            with st.container(border=True):
                st.markdown(f"**{class_item.title}**")

                st.caption(
                    f"{DAYS_OF_WEEK[class_item.day_of_week]}, "
                    f"{class_item.start_time}–{class_item.end_time}"
                )

                with st.form(f"edit_class_form_{class_item.id}"):
                    title = st.text_input(
                        "Название предмета",
                        value=class_item.title,
                        key=f"edit_title_{class_item.id}",
                    )

                    day_of_week = st.selectbox(
                        "День недели",
                        options=range(7),
                        index=class_item.day_of_week,
                        format_func=lambda day: DAYS_OF_WEEK[day],
                        key=f"edit_day_{class_item.id}",
                    )

                    columns = st.columns(2)

                    with columns[0]:
                        start_time = st.time_input(
                            "Время начала",
                            value=datetime.strptime(
                                class_item.start_time,
                                "%H:%M",
                            ).time(),
                            key=f"edit_start_{class_item.id}",
                        )

                    with columns[1]:
                        end_time = st.time_input(
                            "Время окончания",
                            value=datetime.strptime(
                                class_item.end_time,
                                "%H:%M",
                            ).time(),
                            key=f"edit_end_{class_item.id}",
                        )

                    location = st.text_input(
                        "Аудитория",
                        value=class_item.location or "",
                        key=f"edit_location_{class_item.id}",
                    )

                    leader = st.text_input(
                        "Руководитель",
                        value=class_item.leader or "",
                        key=f"edit_leader_{class_item.id}",
                    )

                    submitted = st.form_submit_button(
                        "Сохранить изменения",
                        use_container_width=True,
                    )

                    if submitted:
                        try:
                            if not title.strip():
                                raise ValueError(
                                    "Название предмета не может быть пустым."
                                )

                            updated_class = RecurringClass(
                                id=class_item.id,
                                title=title.strip(),
                                day_of_week=day_of_week,
                                start_time=start_time.strftime("%H:%M"),
                                end_time=end_time.strftime("%H:%M"),
                                location=location.strip() or None,
                                leader=leader.strip() or None,
                            )

                            update_recurring_class(updated_class)

                            st.success("Изменения сохранены.")
                            st.rerun()

                        except Exception as error:
                            st.error(f"Не удалось изменить занятие: {error}")

                if st.button(
                    "Удалить занятие",
                    key=f"delete_class_{class_item.id}",
                    use_container_width=True,
                ):
                    try:
                        delete_recurring_class(class_item.id)
                        st.success("Занятие удалено.")
                        st.rerun()

                    except Exception as error:
                        st.error(f"Не удалось удалить занятие: {error}")


def _render_calendar(events, recurring_classes):
    st.subheader("Календарь")

    if not events and not recurring_classes:
        st.info(
            "Расписание пока пустое. "
            "Добавь постоянные занятия или создай события "
            "через ИИ-помощника."
        )

    if "schedule_week_offset" not in st.session_state:
        st.session_state.schedule_week_offset = 0

    week_start, week_end = calendar_week_bounds(
        st.session_state.schedule_week_offset
    )

    navigation = st.columns([1, 2, 1])

    with navigation[0]:
        if st.button("← Предыдущая", use_container_width=True):
            st.session_state.schedule_week_offset -= 1
            st.rerun()

    with navigation[1]:
        st.markdown(
            f"""
            <div style="
                text-align:center;
                padding:8px 0;
                font-size:16px;
                font-weight:700;
                color:#f5f2ff;
            ">
                {week_start.strftime("%d.%m.%Y")}
                —
                {week_end.strftime("%d.%m.%Y")}
            </div>
            """,
            unsafe_allow_html=True,
        )

    with navigation[2]:
        if st.button("Следующая →", use_container_width=True):
            st.session_state.schedule_week_offset += 1
            st.rerun()

    if st.session_state.schedule_week_offset != 0:
        if st.button("Вернуться к текущей неделе"):
            st.session_state.schedule_week_offset = 0
            st.rerun()

    google_events = visible_google_events(
        st.session_state.get("google_calendar_events", []),
        load_hidden_google_event_ids(),
    )
    result = render_week_view(
        events=events,
        week_start=week_start,
        recurring_classes=recurring_classes,
        google_events=google_events,
    )

    if isinstance(result, dict) and result.get("action") == "hide":
        event_id = str(result.get("event_id", ""))
        action_nonce = result.get("nonce")
        last_nonce = st.session_state.get("last_google_calendar_hide_nonce")
        if (
            result.get("event_kind") == "google"
            and event_id
            and action_nonce != last_nonce
        ):
            st.session_state.last_google_calendar_hide_nonce = action_nonce
            if event_id not in load_hidden_google_event_ids():
                hide_google_event(event_id)
                st.session_state.google_calendar_hidden_notice = (
                    "Событие скрыто из расписания NeuroPlan. "
                    "В Google Calendar оно не изменено."
                )
            st.rerun()

    if isinstance(result, dict) and result.get("action") == "delete":
        event_id = str(result.get("event_id", ""))
        event_kind = result.get("event_kind", "event")
        if event_kind == "google":
            st.info("События Google Calendar доступны только для просмотра.")
            return
        action_nonce = result.get("nonce")

        # Streamlit custom components keep their last value during reruns.
        # Process each click only once, otherwise the same delete action is
        # replayed after st.rerun() and looks like a failed second deletion.
        last_nonce = st.session_state.get("last_schedule_delete_nonce")
        if action_nonce is not None and action_nonce == last_nonce:
            pass
        elif event_id:
            if action_nonce is not None:
                st.session_state.last_schedule_delete_nonce = action_nonce

            try:
                # Read the latest persisted data instead of relying on the
                # list captured before the component emitted its action.
                if event_kind == "recurring":
                    current_classes = get_recurring_classes()
                    if any(
                        str(item.id) == event_id for item in current_classes
                    ):
                        delete_recurring_class(event_id)
                    else:
                        st.info("Это удаление уже было обработано.")
                else:
                    current_events = get_schedule().events
                    if any(
                        str(item.id) == event_id for item in current_events
                    ):
                        delete_event(event_id)
                    else:
                        st.info("Это удаление уже было обработано.")

                st.rerun()
            except Exception as error:
                st.error(f"Не удалось удалить событие: {error}")

    st.caption(
        f"Событий: {len(events)} · "
        f"Постоянных занятий: {len(recurring_classes)}"
    )


def _load_google_events(state, period, calendar_id):
    state.pop("google_calendar_no_calendars", None)
    try:
        if isinstance(period, tuple) and len(period) == 2:
            period_start, period_end = period
        else:
            period_start = period_end = period
        client = GoogleCalendarClient()
        selected_id = calendar_id.strip() or "primary"
        calendars = client.list_calendars()
        if not calendars and selected_id == "primary":
            state["google_calendar_events"] = []
            state["google_calendar_error"] = None
            state["google_calendar_no_calendars"] = True
            return
        # A manually supplied calendar ID need not be in the calendar list.
        events = client.list_events(
            datetime.combine(period_start, time.min),
            datetime.combine(period_end + timedelta(days=1), time.min),
            selected_id,
        )
    except GoogleCalendarError as error:
        message = str(error)
    except Exception:
        message = "Не удалось загрузить события Google Calendar."
    else:
        state["google_calendar_events"] = events
        state["google_calendar_error"] = None
        return

    state.pop("google_calendar_events", None)
    state["google_calendar_error"] = message


def _remember_google_calendar_id():
    st.session_state.selected_google_calendar_id = st.session_state.get(
        "google_calendar_id", "primary"
    )


def render():
    st.markdown(
        '<div class="title">Расписание</div>'
        '<p class="subtitle">'
        "Твой персональный план занятий и событий на неделю."
        "</p>",
        unsafe_allow_html=True,
    )
    hidden_notice = st.session_state.pop("google_calendar_hidden_notice", None)
    if hidden_notice:
        st.success(hidden_notice)

    try:
        schedule = get_schedule()
        recurring_classes = get_recurring_classes()

    except Exception as error:
        st.error(f"Не удалось загрузить расписание: {error}")
        return

    with st.expander("Настроить личное время", expanded=False):
        _render_personal_time_settings()

    _render_add_recurring_class()
    _render_manage_recurring_classes(recurring_classes)

    st.divider()

    with st.expander("Google Calendar (только чтение)"):
        st.caption(
            "События Google Calendar показываются отдельно от локального "
            "расписания и не изменяются NeuroPlan."
        )
        google_col, date_col = st.columns(2)
        with google_col:
            google_calendar_id = st.text_input(
                "ID календаря",
                value=st.session_state.get(
                    "selected_google_calendar_id", "primary"
                ),
                key="google_calendar_id",
                on_change=_remember_google_calendar_id,
            )
        with date_col:
            default_period = calendar_week_bounds(
                st.session_state.get("schedule_week_offset", 0)
            )
            sync_google_calendar_period(
                st.session_state,
                default_period,
                legacy_default=(
                    date.today(),
                    date.today() + timedelta(days=6),
                ),
            )
            google_period = st.date_input(
                "Период Google Calendar",
                value=default_period,
                key="google_calendar_period",
            )
        if st.button("Загрузить события Google", key="load_google_events"):
            _load_google_events(
                st.session_state, google_period, google_calendar_id
            )
        if st.session_state.get("google_calendar_error"):
            st.error(st.session_state.google_calendar_error)
        elif st.session_state.get("google_calendar_no_calendars"):
            st.info("Доступные календари Google не найдены.")
        elif "google_calendar_events" in st.session_state:
            # Keep the MCP result intact; hidden IDs filter only the grid.
            google_events, hidden_google_events = partition_google_events(
                st.session_state.google_calendar_events,
                load_hidden_google_event_ids(),
            )
            if not st.session_state.google_calendar_events:
                st.info("В выбранном промежутке нет событий")
            for event in google_events:
                st.markdown(
                    f"**{event['title']}** · "
                    f"{event['start'].strftime('%d.%m.%Y %H:%M')}–"
                    f"{event['end'].strftime('%H:%M')}"
                )
                if event.get("description"):
                    st.caption(event["description"])

            if hidden_google_events:
                with st.expander(
                    f"Ранее скрытые события ({len(hidden_google_events)})"
                ):
                    for event in hidden_google_events:
                        event_id = str(event.get("id", ""))
                        restore_col, action_col = st.columns([4, 1])
                        with restore_col:
                            st.markdown(
                                f"**{event['title']}** · "
                                f"{event['start'].strftime('%d.%m.%Y %H:%M')}–"
                                f"{event['end'].strftime('%H:%M')}"
                            )
                        with action_col:
                            if st.button(
                                "Восстановить",
                                key=f"restore_google_event_{event_id}",
                                use_container_width=True,
                            ):
                                restore_google_event(event_id)
                                hidden_notice = (
                                    "Событие снова отображается в расписании."
                                )
                                st.session_state.update(
                                    {
                                        "google_calendar_hidden_notice": (
                                            hidden_notice
                                        )
                                    }
                                )
                                st.rerun()

    if schedule.events:
        _render_statistics(schedule.events)
        st.divider()

    _render_calendar(
        events=schedule.events,
        recurring_classes=recurring_classes,
    )
