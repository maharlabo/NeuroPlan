from datetime import date
import streamlit as st
from components.task_card import render_task_card


def render():
    st.markdown('<div class="title">Мои задания</div><p class="subtitle">Управляй учебными задачами и их приоритетами.</p>',unsafe_allow_html=True)
    with st.expander("＋ Добавить новое задание"):
        with st.form("task_form"):
            title=st.text_input("Название задания"); a,b=st.columns(2); subject=a.text_input("Предмет"); deadline=b.date_input("Дедлайн",min_value=date.today()); priority=st.selectbox("Приоритет",["Высокий","Средний","Низкий"])
            if st.form_submit_button("Добавить и проанализировать") and title:
                st.session_state.tasks.insert(0,{"title":title,"subject":subject or "Без предмета","deadline":deadline.strftime("%d.%m.%Y"),"priority":priority,"duration":"~90 мин","kind":"Учёба","color":"#7c3aed"}); st.toast("Задание добавлено и проанализировано ✨")
    for index,task in enumerate(st.session_state.tasks):
        left,right=st.columns([5,1]);
        with left: render_task_card(task)
        with right:
            if st.button("Удалить",key=f"delete-{index}"): st.session_state.tasks.pop(index); st.rerun()
