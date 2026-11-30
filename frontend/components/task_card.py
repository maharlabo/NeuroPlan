import streamlit as st


def render_task_card(task):
    st.markdown(f'<div class="task-card"><h4>{task["title"]}</h4><span class="tag" style="background:{task["color"]}33;color:#d2bdff">{task["subject"]}</span><span class="tag" style="background:#ffffff13;color:#cbc5e1">{task["priority"]} приоритет</span><p class="item-sub">⏳ {task["deadline"]} &nbsp; • &nbsp; Оценка ИИ: {task["duration"]}</p></div>',unsafe_allow_html=True)
