import streamlit as st
from components.schedule_view import render_schedule_rows


def render():
    st.markdown('<div class="title">Расписание</div><p class="subtitle">Интеллектуальный план с учётом занятий и дедлайнов.</p>',unsafe_allow_html=True)
    days=st.tabs(["Пн, 30 ноя","Вт, 1 дек","Ср, 2 дек","Чт, 3 дек","Пт, 4 дек"])
    with days[0]: st.markdown('<div class="panel"><div class="panel-title">Понедельник, 30 ноября</div>',unsafe_allow_html=True); render_schedule_rows(st.session_state.schedule); st.markdown('</div>',unsafe_allow_html=True)
    for day in days[1:]:
        with day: st.info("Нет задач на этот день. Перестрой расписание, чтобы ИИ распределил нагрузку.")
    if st.button("✨ Перестроить расписание с ИИ"): st.toast("Готово! План построен без конфликтов.")
