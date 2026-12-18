from pathlib import Path

import streamlit as st
from components.sidebar import inject_css, render_sidebar
from pages import assistant, dashboard, schedule

st.set_page_config(
    page_title="NeuroPlan",
    page_icon=str(
        Path(__file__).resolve().parent / "assets" / "logo_brain.png"
    ),
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_css()

pages = [
    (
        "Главная",
        "home.png",
        st.Page(
            dashboard.render,
            title="Главная",
            url_path="dashboard",
            default=True,
        ),
    ),
    (
        "Расписание",
        "schedule.png",
        st.Page(
            schedule.render,
            title="Расписание",
            url_path="schedule",
        ),
    ),
    (
        "ИИ-помощник",
        "assistant.png",
        st.Page(
            assistant.render,
            title="ИИ-помощник",
            url_path="assistant",
        ),
    ),
]

active_page = st.navigation(
    [page for _, _, page in pages],
    position="hidden",
)

render_sidebar(pages)

active_page.run()
