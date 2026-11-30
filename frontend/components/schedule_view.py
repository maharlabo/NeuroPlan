import streamlit as st


def render_schedule_rows(items):
    for time,title,detail,kind,color in items:
        st.markdown(f'<div class="timeline-row"><div class="timeline-time">{time}</div><div class="dot" style="--dot:{color}"></div><div><div class="item-title">{title}</div><div class="item-sub">{detail}</div></div><span class="pill" style="background:{color}">{kind}</span></div>',unsafe_allow_html=True)
