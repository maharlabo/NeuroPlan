import streamlit as st
from components.sidebar import inject_css, init_data, render_sidebar
from pages import assistant, availability, dashboard, schedule, tasks

st.set_page_config(page_title="NeuroPlan", page_icon="🧠", layout="wide", initial_sidebar_state="expanded")
init_data()
inject_css()

pages = [
    ("Главная", "🏠", st.Page(dashboard.render, title="Главная", url_path="dashboard", default=True)),
    ("Мои задания", "✅", st.Page(tasks.render, title="Мои задания", url_path="tasks")),
    ("Расписание", "📅", st.Page(schedule.render, title="Расписание", url_path="schedule")),
    ("Моя доступность", "⏱️", st.Page(availability.render, title="Моя доступность", url_path="availability")),
    ("ИИ-помощник", "🤖", st.Page(assistant.render, title="ИИ-помощник", url_path="assistant")),
]
active_page = st.navigation([page for _, _, page in pages], position="hidden")
render_sidebar(pages)
active_page.run()
